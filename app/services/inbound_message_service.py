from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import and_, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.errors import AppError, RateLimitError, ValidationAppError
from app.core.logging import set_log_context
from app.core.ratelimit import get_rate_limiter
from app.domain.handoff_rules import should_handoff
from app.domain.models import Channel, ConversationStatus, Message, MessageDirection
from app.domain.safety_rules import evaluate_inbound_text
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository
from app.repositories.session_repository import SessionRepository
from app.repositories.settings_repository import SettingsRepository
from app.services.flow_engine import FlowEngine
from app.services.handoff_service import HandoffService
from app.services.template_router_service import TemplateRouterService

logger = logging.getLogger(__name__)


class TextSender(Protocol):
    async def send_text(
        self,
        *,
        company_id: str,
        contact_id: str,
        text: str,
        reply_to_message_id: str | None = None,
    ) -> Any: ...


@dataclass(slots=True)
class InboundMessageCommand:
    company_id: str
    channel: Channel
    contact_id: str
    external_message_id: str | None
    text: str | None
    raw_payload: dict[str, Any]
    external_thread_id: str | None = None


@dataclass(slots=True)
class InboundMessageResult:
    status: str
    action: str
    conversation_id: uuid.UUID
    inbound_message_id: uuid.UUID
    outbound_message_id: uuid.UUID | None = None
    template_key: str | None = None
    handoff: bool = False


class InboundMessageService:
    def __init__(
        self,
        *,
        session: Session,
        template_router_service: TemplateRouterService,
        handoff_service: HandoffService,
        sender_client: TextSender,
    ) -> None:
        self.session = session
        self.template_router_service = template_router_service
        self.handoff_service = handoff_service
        self.sender_client = sender_client

        self.conversation_repository = ConversationRepository(session)
        self.message_repository = MessageRepository(session)
        self.session_repository = SessionRepository(session)
        self.settings_repository = SettingsRepository(session)
        self.rate_limiter = get_rate_limiter()

    async def process(self, command: InboundMessageCommand) -> InboundMessageResult:
        safety = evaluate_inbound_text(command.text)
        if not safety.is_valid:
            raise ValidationAppError(
                message=f"Inbound message rejected: {safety.reason}",
                code="invalid_inbound_message",
            )

        rate_key = f"{command.company_id}:{command.channel.value}:{command.contact_id}"
        if not self.rate_limiter.allow(rate_key):
            raise RateLimitError(message="Too many inbound messages for this contact")

        try:
            if command.external_message_id:
                existing = self.message_repository.get_by_external_message_id(
                    company_id=command.company_id,
                    channel=command.channel,
                    external_message_id=command.external_message_id,
                )
                if existing is not None and existing.direction == MessageDirection.INBOUND:
                    logger.info(
                        "inbound_message_duplicate",
                        extra={
                            "event": "inbound_message_duplicate",
                            "company_id": command.company_id,
                            "contact_id": command.contact_id,
                            "message_id": str(existing.id),
                            "external_message_id": command.external_message_id,
                            "channel": command.channel.value,
                        },
                    )
                    return InboundMessageResult(
                        status="processed",
                        action="duplicate",
                        conversation_id=existing.conversation_id,
                        inbound_message_id=existing.id,
                    )
            else:
                # Synthetic dedup for providers that do not send external_message_id.
                # 5s window avoids immediate replay/duplicate inserts without affecting normal chat.
                text_for_hash = (safety.normalized_text or "")[:100]
                synthetic_key = hashlib.sha256(
                    f"{command.company_id}:{command.channel.value}:{command.contact_id}:{text_for_hash}".encode()
                ).hexdigest()
                dedup_since = datetime.now(UTC) - timedelta(seconds=5)
                duplicate_stmt = (
                    select(Message)
                    .where(
                        and_(
                            Message.company_id == command.company_id,
                            Message.channel == command.channel,
                            Message.contact_id == command.contact_id,
                            Message.direction == MessageDirection.INBOUND,
                            Message.text == safety.normalized_text,
                            Message.created_at >= dedup_since,
                        )
                    )
                    .order_by(Message.created_at.desc(), Message.id.desc())
                    .limit(1)
                )
                existing = self.session.scalar(duplicate_stmt)
                if existing is not None:
                    logger.info(
                        "inbound_message_duplicate_synthetic",
                        extra={
                            "event": "inbound_message_duplicate_synthetic",
                            "company_id": command.company_id,
                            "contact_id": command.contact_id,
                            "message_id": str(existing.id),
                            "synthetic_dedup_key": synthetic_key,
                            "channel": command.channel.value,
                        },
                    )
                    return InboundMessageResult(
                        status="processed",
                        action="duplicate",
                        conversation_id=existing.conversation_id,
                        inbound_message_id=existing.id,
                    )

            conversation = self.conversation_repository.get_by_contact(
                company_id=command.company_id,
                channel=command.channel,
                external_contact_id=command.contact_id,
            )
            if conversation is None:
                conversation = self.conversation_repository.create(
                    company_id=command.company_id,
                    channel=command.channel,
                    external_contact_id=command.contact_id,
                    external_thread_id=command.external_thread_id,
                )
                logger.info(
                    "conversation_created",
                    extra={
                        "event": "conversation_created",
                        "company_id": command.company_id,
                        "contact_id": command.contact_id,
                        "conversation_id": str(conversation.id),
                        "channel": command.channel.value,
                    },
                )
            else:
                if command.external_thread_id and not conversation.external_thread_id:
                    conversation.external_thread_id = command.external_thread_id
                self.conversation_repository.touch_last_message(conversation)

            inbound_message = self.message_repository.create(
                company_id=command.company_id,
                conversation_id=conversation.id,
                channel=command.channel,
                direction=MessageDirection.INBOUND,
                contact_id=command.contact_id,
                text=safety.normalized_text,
                payload=command.raw_payload,
                status="received",
                external_message_id=command.external_message_id,
            )

            set_log_context(
                company_id=command.company_id,
                contact_id=command.contact_id,
                message_id=str(inbound_message.id),
            )
            logger.info(
                "inbound_message_persisted",
                extra={
                    "event": "inbound_message_persisted",
                    "company_id": command.company_id,
                    "contact_id": command.contact_id,
                    "message_id": str(inbound_message.id),
                    "external_message_id": command.external_message_id,
                    "conversation_id": str(conversation.id),
                    "channel": command.channel.value,
                },
            )

            active_session = self.session_repository.get_active_for_conversation(
                company_id=command.company_id,
                conversation_id=conversation.id,
            )
            if active_session is None:
                active_session = self.session_repository.create(
                    company_id=command.company_id,
                    conversation_id=conversation.id,
                    channel=command.channel,
                    state={"started_by": "inbound_message"},
                )

            settings_map = self.settings_repository.as_map(company_id=command.company_id)
            memory_settings = self._memory_settings(settings_map)
            session_state = self._inject_contact_memory(
                conversation=conversation,
                session_state=dict(active_session.state or {}),
                memory_settings=memory_settings,
            )
            self.session_repository.update_state(active_session, session_state)

            # ── Flow engine integration ─────────────────────────────
            from app.core.config import get_settings

            app_settings = get_settings()
            if app_settings.enable_flow_engine:
                flow_engine = FlowEngine(
                    db=self.session,
                    sender=self.sender_client,
                    company_id=command.company_id,
                    channel=command.channel,
                    contact_id=command.contact_id,
                    conversation_id=conversation.id,
                )
                session_state = dict(active_session.state or {})
                try:
                    # If already inside a flow, let the engine handle the message
                    if flow_engine.is_in_flow(session_state):
                        handled = await flow_engine.handle_inbound(
                            session=active_session,
                            inbound_text=safety.normalized_text,
                            raw_payload=command.raw_payload,
                        )
                        if handled:
                            state_after_handle = dict(active_session.state or {})
                            if state_after_handle.get("handoff_requested") is True:
                                self.handoff_service.apply_handoff(
                                    conversation=conversation,
                                    reason="flow_requested_handoff",
                                    triggered_by="flow_engine",
                                    commit=False,
                                )
                                self.session.commit()
                                return InboundMessageResult(
                                    status="processed",
                                    action="handoff",
                                    conversation_id=conversation.id,
                                    inbound_message_id=inbound_message.id,
                                    handoff=True,
                                )
                            self.session.commit()
                            return InboundMessageResult(
                                status="processed",
                                action="flow_step",
                                conversation_id=conversation.id,
                                inbound_message_id=inbound_message.id,
                            )

                    # Check if the inbound text triggers a new flow
                    trigger_flow = flow_engine.find_trigger_flow(safety.normalized_text)
                    if trigger_flow is not None:
                        started = await flow_engine.start_flow(
                            session=active_session,
                            flow_id=trigger_flow.id,
                        )
                        if started:
                            self.session.commit()
                            return InboundMessageResult(
                                status="processed",
                                action="flow_started",
                                conversation_id=conversation.id,
                                inbound_message_id=inbound_message.id,
                            )
                except AppError as exc:
                    logger.warning(
                        "flow_engine_inbound_error",
                        extra={
                            "event": "flow_engine_inbound_error",
                            "company_id": command.company_id,
                            "contact_id": command.contact_id,
                            "conversation_id": str(conversation.id),
                            "error_code": getattr(exc, "code", "app_error"),
                            "error_message": str(getattr(exc, "message", str(exc))),
                            "channel": command.channel.value,
                        },
                    )
                except Exception:
                    logger.exception(
                        "flow_engine_inbound_unexpected_error",
                        extra={
                            "event": "flow_engine_inbound_unexpected_error",
                            "company_id": command.company_id,
                            "contact_id": command.contact_id,
                            "conversation_id": str(conversation.id),
                            "channel": command.channel.value,
                        },
                    )
            # ── End flow engine ─────────────────────────────────────

            handoff_keywords = settings_map.get("handoff_keywords")
            if handoff_keywords is not None and not isinstance(handoff_keywords, list):
                handoff_keywords = None
            if isinstance(handoff_keywords, list):
                handoff_keywords = [str(item) for item in handoff_keywords if item is not None]

            handoff_decision = should_handoff(safety.normalized_text, handoff_keywords)
            if conversation.status == ConversationStatus.HANDOFF or handoff_decision.should_handoff:
                if conversation.status != ConversationStatus.HANDOFF:
                    self.handoff_service.apply_handoff(
                        conversation=conversation,
                        reason=handoff_decision.reason,
                        triggered_by="inbound_rule",
                        commit=False,
                    )
                elif active_session.is_active:
                    self.session_repository.deactivate(active_session)

                session_state = dict(active_session.state or {})
                session_state.update(
                    {
                        "last_inbound_message_id": str(inbound_message.id),
                        "last_action": "handoff",
                    }
                )
                self.session_repository.update_state(active_session, session_state)
                self.session.commit()

                logger.info(
                    "inbound_routed_to_handoff",
                    extra={
                        "event": "inbound_routed_to_handoff",
                        "company_id": command.company_id,
                        "contact_id": command.contact_id,
                        "message_id": str(inbound_message.id),
                        "conversation_id": str(conversation.id),
                        "channel": command.channel.value,
                    },
                )
                return InboundMessageResult(
                    status="processed",
                    action="handoff",
                    conversation_id=conversation.id,
                    inbound_message_id=inbound_message.id,
                    handoff=True,
                )

            route_decision = self.template_router_service.route(
                company_id=command.company_id,
                channel=command.channel,
                text=safety.normalized_text,
            )

            outbound_message_id: uuid.UUID | None = None
            if route_decision.matched and route_decision.response_text:
                outbound_message = self.message_repository.create(
                    company_id=command.company_id,
                    conversation_id=conversation.id,
                    channel=command.channel,
                    direction=MessageDirection.OUTBOUND,
                    contact_id=command.contact_id,
                    text=route_decision.response_text,
                    payload={
                        "origin": "template_router",
                        "template_key": route_decision.template_key,
                        "reply_to": command.external_message_id,
                    },
                    status="queued",
                    template_key=route_decision.template_key,
                )
                outbound_message_id = outbound_message.id
                try:
                    send_result = await self.sender_client.send_text(
                        company_id=command.company_id,
                        contact_id=command.contact_id,
                        text=route_decision.response_text,
                        reply_to_message_id=command.external_message_id,
                    )
                    outbound_message.status = getattr(send_result, "status", "sent")
                    outbound_message.external_message_id = getattr(send_result, "provider_message_id", None)
                    logger.info(
                        "template_response_sent",
                        extra={
                            "event": "template_response_sent",
                            "company_id": command.company_id,
                            "contact_id": command.contact_id,
                            "message_id": str(outbound_message.id),
                            "conversation_id": str(conversation.id),
                            "template_key": route_decision.template_key,
                            "channel": command.channel.value,
                        },
                    )
                    action = "auto_reply"
                except AppError as exc:
                    payload = dict(outbound_message.payload or {})
                    payload["send_error"] = {
                        "code": getattr(exc, "code", "app_error"),
                        "message": str(getattr(exc, "message", str(exc))),
                    }
                    outbound_message.payload = payload
                    outbound_message.status = "failed"
                    logger.warning(
                        "template_response_send_failed",
                        extra={
                            "event": "template_response_send_failed",
                            "company_id": command.company_id,
                            "contact_id": command.contact_id,
                            "message_id": str(outbound_message.id),
                            "conversation_id": str(conversation.id),
                            "template_key": route_decision.template_key,
                            "error_code": payload["send_error"]["code"],
                            "channel": command.channel.value,
                        },
                    )
                    action = "auto_reply_failed"
            else:
                fallback_text = self._build_fallback_reply(
                    text=safety.normalized_text,
                    settings_map=settings_map,
                )
                outbound_message = self.message_repository.create(
                    company_id=command.company_id,
                    conversation_id=conversation.id,
                    channel=command.channel,
                    direction=MessageDirection.OUTBOUND,
                    contact_id=command.contact_id,
                    text=fallback_text,
                    payload={
                        "origin": "fallback",
                        "reply_to": command.external_message_id,
                    },
                    status="queued",
                )
                outbound_message_id = outbound_message.id
                try:
                    send_result = await self.sender_client.send_text(
                        company_id=command.company_id,
                        contact_id=command.contact_id,
                        text=fallback_text,
                        reply_to_message_id=command.external_message_id,
                    )
                    outbound_message.status = getattr(send_result, "status", "sent")
                    outbound_message.external_message_id = getattr(send_result, "provider_message_id", None)
                    action = "fallback_reply"
                    logger.info(
                        "fallback_response_sent",
                        extra={
                            "event": "fallback_response_sent",
                            "company_id": command.company_id,
                            "contact_id": command.contact_id,
                            "message_id": str(outbound_message.id),
                            "conversation_id": str(conversation.id),
                            "channel": command.channel.value,
                        },
                    )
                except AppError as exc:
                    payload = dict(outbound_message.payload or {})
                    payload["send_error"] = {
                        "code": getattr(exc, "code", "app_error"),
                        "message": str(getattr(exc, "message", str(exc))),
                    }
                    outbound_message.payload = payload
                    outbound_message.status = "failed"
                    logger.warning(
                        "fallback_response_send_failed",
                        extra={
                            "event": "fallback_response_send_failed",
                            "company_id": command.company_id,
                            "contact_id": command.contact_id,
                            "message_id": str(outbound_message.id),
                            "conversation_id": str(conversation.id),
                            "error_code": payload["send_error"]["code"],
                            "channel": command.channel.value,
                        },
                    )
                    action = "fallback_reply_failed"

            session_state = dict(active_session.state or {})
            session_state.update(
                {
                    "last_inbound_message_id": str(inbound_message.id),
                    "last_action": action,
                    "last_template_key": route_decision.template_key,
                }
            )
            self.session_repository.update_state(active_session, session_state)
            self.session.commit()

            return InboundMessageResult(
                status="processed",
                action=action,
                conversation_id=conversation.id,
                inbound_message_id=inbound_message.id,
                outbound_message_id=outbound_message_id,
                template_key=route_decision.template_key,
                handoff=False,
            )
        except AppError:
            self.session.rollback()
            raise
        except Exception:
            self.session.rollback()
            logger.exception(
                "inbound_message_processing_failed",
                extra={
                    "event": "inbound_message_processing_failed",
                    "company_id": command.company_id,
                    "contact_id": command.contact_id,
                    "external_message_id": command.external_message_id,
                    "channel": command.channel.value,
                },
            )
            raise

    def _build_fallback_reply(self, *, text: str, settings_map: dict[str, Any]) -> str:
        default_response = settings_map.get(
            "default_response",
            (
                "Olá! Recebi sua mensagem. No momento não tenho uma resposta automática "
                "para isso, mas nossa equipe vai te atender em breve! 😊"
            ),
        )
        smart_enabled = settings_map.get("smart_fallback_enabled", True)
        if not smart_enabled:
            return default_response

        text_norm = (text or "").strip().lower()
        if not text_norm:
            return default_response

        if any(token in text_norm for token in ["desculpa", "perdao", "foi mal"]):
            return "Sem problemas quanto ao horário! Estou aqui para ajudar 😊"

        if any(token in text_norm for token in ["oi", "ola", "bom dia", "boa tarde", "boa noite"]):
            return "Oi! Tudo bem? 😊 Antes de te passar os detalhes, qual é o seu nome?"

        if any(token in text_norm for token in ["horario", "funciona", "abre", "fecha"]):
            hours = settings_map.get("store_hours", "segunda a sábado, das 9h às 19h")
            return f"Claro! Nosso horário é {hours} 🕘"

        if any(token in text_norm for token in ["endereco", "onde fica", "localizacao"]):
            address = settings_map.get(
                "store_address",
                "Rua Exemplo, 123 - Centro, Salvador/BA",
            )
            return f"Perfeito! Nosso endereço é {address} 📍"

        if "retir" in text_norm and "pedido" in text_norm:
            return "Ótimo! Me passa o número do pedido e o melhor horário para retirada 🙌"

        if any(token in text_norm for token in ["novidade", "catalogo", "roupa", "look"]):
            return "Perfeito! Posso abrir nosso catálogo por categoria agora 😍"

        if any(token in text_norm for token in ["atendente", "humano", "pessoa"]):
            return "Claro! Vou te conectar com um atendente agora 😊"

        return default_response

    @staticmethod
    def _to_bool(value: Any, *, default: bool) -> bool:
        if value is None:
            return default
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            token = value.strip().lower()
            if token in {"false", "0", "off", "nao", "não"}:
                return False
            if token in {"true", "1", "on", "sim"}:
                return True
        return bool(value)

    @staticmethod
    def _to_positive_int(value: Any, *, default: int) -> int:
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return default
        return parsed if parsed > 0 else default

    @staticmethod
    def _normalize_memory_fields(value: Any) -> list[str]:
        default = ["name", "phone", "email", "interest"]
        if not isinstance(value, list):
            return default
        fields: list[str] = []
        for item in value:
            token = str(item or "").strip().lower()
            if token and token not in fields:
                fields.append(token)
        return fields or default

    @classmethod
    def _memory_settings(cls, settings_map: dict[str, Any]) -> dict[str, Any]:
        return {
            "enabled": cls._to_bool(settings_map.get("memory_enabled"), default=True),
            "ttl_days": cls._to_positive_int(settings_map.get("memory_ttl_days"), default=90),
            "fields": cls._normalize_memory_fields(settings_map.get("memory_fields")),
        }

    @staticmethod
    def _parse_iso_datetime(value: Any) -> datetime | None:
        if not isinstance(value, str) or not value.strip():
            return None
        raw = value.strip()
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)

    def _inject_contact_memory(
        self,
        *,
        conversation,
        session_state: dict[str, Any],
        memory_settings: dict[str, Any],
    ) -> dict[str, Any]:
        enabled = bool(memory_settings.get("enabled", True))
        ttl_days = int(memory_settings.get("ttl_days", 90))
        fields = list(memory_settings.get("fields") or ["name", "phone", "email", "interest"])
        now = datetime.now(UTC)

        profile = dict(conversation.contact_profile or {})
        expires_at = self._parse_iso_datetime(profile.get("memory_expires_at"))

        if expires_at is not None and expires_at <= now:
            cleaned = {
                key: value
                for key, value in profile.items()
                if key not in {*fields, "memory_updated_at", "memory_expires_at"}
            }
            if cleaned != profile:
                conversation.contact_profile = cleaned
                flag_modified(conversation, "contact_profile")
                self.session.add(conversation)
            profile = cleaned
            logger.info(
                "memory_expired",
                extra={
                    "event": "memory_expired",
                    "company_id": conversation.company_id,
                    "conversation_id": str(conversation.id),
                },
            )

        profile_data = {
            key: profile.get(key)
            for key in fields
            if isinstance(profile.get(key), str) and str(profile.get(key)).strip()
        }

        session_state["memory_enabled"] = enabled
        session_state["memory_ttl_days"] = ttl_days
        session_state["memory_fields"] = fields
        session_state["profile_memory"] = profile_data if enabled else {}

        event_name = "memory_hit" if enabled and profile_data else "memory_miss"
        logger.info(
            event_name,
            extra={
                "event": event_name,
                "company_id": conversation.company_id,
                "conversation_id": str(conversation.id),
                "memory_fields": sorted(profile_data.keys()),
            },
        )
        return session_state
