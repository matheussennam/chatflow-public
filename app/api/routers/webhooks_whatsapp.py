from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, ValidationError

from app.api.dependencies import get_whatsapp_inbound_message_service
from app.core.config import get_settings
from app.core.errors import ForbiddenError, ValidationAppError
from app.core.logging import set_log_context
from app.core.security import verify_meta_signature
from app.domain.models import Channel
from app.services.inbound_message_service import (
    InboundMessageCommand,
    InboundMessageResult,
    InboundMessageService,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks/whatsapp", tags=["webhooks", "whatsapp"])


class WhatsAppWebhookEvent(BaseModel):
    company_id: str = Field(min_length=1, max_length=64)
    contact_id: str = Field(min_length=1, max_length=128)
    message_id: str | None = Field(default=None, max_length=128)
    text: str | None = Field(default=None)
    thread_id: str | None = Field(default=None, max_length=128)
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvolutionKey(BaseModel):
    remoteJid: str
    id: str | None = None
    fromMe: bool | None = None


class EvolutionMessage(BaseModel):
    conversation: str | None = None
    extendedTextMessage: dict[str, Any] | None = None
    imageMessage: dict[str, Any] | None = None
    videoMessage: dict[str, Any] | None = None
    listResponseMessage: dict[str, Any] | None = None
    buttonsResponseMessage: dict[str, Any] | None = None
    templateButtonReplyMessage: dict[str, Any] | None = None
    interactiveResponseMessage: dict[str, Any] | None = None


class EvolutionData(BaseModel):
    key: EvolutionKey
    message: EvolutionMessage | None = None
    messageTimestamp: int | str | None = None


class EvolutionWebhook(BaseModel):
    event: str
    instance: str | None = None
    data: EvolutionData


class WebhookProcessResponse(BaseModel):
    status: str
    action: str
    conversation_id: str
    inbound_message_id: str
    outbound_message_id: str | None = None
    template_key: str | None = None
    handoff: bool

    @classmethod
    def from_service_result(cls, result: InboundMessageResult) -> WebhookProcessResponse:
        if result.action == "ignored_event":
            return cls(
                status=result.status,
                action=result.action,
                conversation_id="",
                inbound_message_id="",
                outbound_message_id=str(result.outbound_message_id) if result.outbound_message_id else None,
                template_key=result.template_key,
                handoff=result.handoff,
            )
        return cls(
            status=result.status,
            action=result.action,
            conversation_id=str(result.conversation_id),
            inbound_message_id=str(result.inbound_message_id),
            outbound_message_id=str(result.outbound_message_id) if result.outbound_message_id else None,
            template_key=result.template_key,
            handoff=result.handoff,
        )


def _normalize_contact_id(remote_jid: str) -> str:
    # Evolution/Baileys may send different JID flavors:
    # - 5511999999999@s.whatsapp.net
    # - 5511999999999:17@s.whatsapp.net
    # - 189197637959687@lid (privacy-preserving LID)
    #
    # For @lid, Evolution sendText expects the full jid (with suffix).
    # For @s.whatsapp.net, use digits-only number.
    jid = (remote_jid or "").strip()
    if not jid:
        return jid

    if "@" not in jid:
        base = jid.split(":", 1)[0]
        digits = "".join(char for char in base if char.isdigit())
        return digits or base

    local_part, domain = jid.split("@", 1)
    local_part = local_part.split(":", 1)[0]
    domain = domain.lower()

    if domain == "lid":
        return f"{local_part}@{domain}"

    if domain in {"s.whatsapp.net", "c.us"}:
        digits = "".join(char for char in local_part if char.isdigit())
        return digits or local_part

    # Keep unsupported/unknown JIDs explicit instead of stripping blindly.
    return f"{local_part}@{domain}"


def _extract_text(message: EvolutionMessage | None) -> str | None:
    if message is None:
        return None
    if message.conversation:
        return message.conversation
    if message.extendedTextMessage and isinstance(message.extendedTextMessage, dict):
        text = message.extendedTextMessage.get("text")
        if isinstance(text, str) and text.strip():
            return text.strip()
    if message.imageMessage and isinstance(message.imageMessage, dict):
        caption = message.imageMessage.get("caption")
        if isinstance(caption, str) and caption.strip():
            return caption.strip()
    if message.videoMessage and isinstance(message.videoMessage, dict):
        caption = message.videoMessage.get("caption")
        if isinstance(caption, str) and caption.strip():
            return caption.strip()
    interactive = _extract_interactive_text(message)
    if interactive:
        return interactive
    return None


def _extract_interactive_text(message: EvolutionMessage) -> str | None:
    candidates = [
        message.listResponseMessage,
        message.buttonsResponseMessage,
        message.templateButtonReplyMessage,
        message.interactiveResponseMessage,
    ]
    for payload in candidates:
        extracted = _extract_selection_from_payload(payload)
        if extracted:
            return extracted
    return None


def _extract_selection_from_payload(payload: dict[str, Any] | None) -> str | None:
    if not isinstance(payload, dict):
        return None

    single_reply = payload.get("singleSelectReply")
    if isinstance(single_reply, dict):
        nested = _extract_selection_from_payload(single_reply)
        if nested:
            return nested

    native_flow = payload.get("nativeFlowResponseMessage")
    if isinstance(native_flow, dict):
        params_json = native_flow.get("paramsJson")
        if isinstance(params_json, str) and params_json.strip():
            try:
                parsed = json.loads(params_json)
            except Exception:
                parsed = None
            if isinstance(parsed, dict):
                nested = _extract_selection_from_payload(parsed)
                if nested:
                    return nested

    nested = payload.get("response")
    if isinstance(nested, dict):
        nested_value = _extract_selection_from_payload(nested)
        if nested_value:
            return nested_value

    for key in (
        "selectedRowId",
        "selectedButtonId",
        "selectedId",
        "id",
        "selectedDisplayText",
        "displayText",
        "title",
    ):
        raw_value = payload.get(key)
        if isinstance(raw_value, str) and raw_value.strip():
            return raw_value.strip()

    return None


def parse_whatsapp_payload(payload: dict[str, Any]) -> WhatsAppWebhookEvent | None:
    try:
        return WhatsAppWebhookEvent.model_validate(payload)
    except ValidationError:
        pass

    try:
        evo = EvolutionWebhook.model_validate(payload)
    except ValidationError as exc:
        raise ValidationAppError(
            message="Invalid WhatsApp webhook payload",
            code="invalid_whatsapp_payload",
            details={"errors": exc.errors()},
        ) from exc

    if evo.data.key.fromMe is True:
        return None

    contact_id = _normalize_contact_id(evo.data.key.remoteJid)
    text = _extract_text(evo.data.message)

    if not text:
        return None

    return WhatsAppWebhookEvent(
        company_id=evo.instance or get_settings().default_company_id,
        contact_id=contact_id,
        message_id=evo.data.key.id,
        text=text,
        thread_id=None,
        metadata={
            "event": evo.event,
            "instance": evo.instance,
            **({"messageTimestamp": evo.data.messageTimestamp} if evo.data.messageTimestamp is not None else {}),
        },
    )


def _verify_whatsapp_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> str:
    settings = get_settings()
    if hub_mode != "subscribe" or hub_verify_token != settings.whatsapp_verify_token:
        raise ForbiddenError(message="Invalid WhatsApp webhook verify token")
    return hub_challenge or ""


@router.get("", response_class=PlainTextResponse, summary="Meta webhook verification")
def verify_whatsapp_webhook_root(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> str:
    return _verify_whatsapp_webhook(
        hub_mode=hub_mode,
        hub_verify_token=hub_verify_token,
        hub_challenge=hub_challenge,
    )


@router.get("/verify", response_class=PlainTextResponse, summary="Meta webhook verification (legacy)")
def verify_whatsapp_webhook_legacy(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> str:
    return _verify_whatsapp_webhook(
        hub_mode=hub_mode,
        hub_verify_token=hub_verify_token,
        hub_challenge=hub_challenge,
    )


@router.post("", response_model=WebhookProcessResponse, summary="Inbound WhatsApp webhook")
async def receive_whatsapp_webhook(
    request: Request,
    payload: dict[str, Any],
    service: InboundMessageService = Depends(get_whatsapp_inbound_message_service),
) -> WebhookProcessResponse:
    return await _process_whatsapp_webhook(request=request, payload=payload, service=service)


@router.post(
    "/{event_name}",
    response_model=WebhookProcessResponse,
    summary="Inbound WhatsApp webhook by event",
)
async def receive_whatsapp_webhook_by_event(
    request: Request,
    payload: dict[str, Any],
    event_name: str = Path(..., min_length=1, max_length=80),
    service: InboundMessageService = Depends(get_whatsapp_inbound_message_service),
) -> WebhookProcessResponse:
    normalized_payload = dict(payload or {})
    normalized_payload.setdefault("event", event_name)
    return await _process_whatsapp_webhook(
        request=request,
        payload=normalized_payload,
        service=service,
    )


async def _process_whatsapp_webhook(
    *,
    request: Request,
    payload: dict[str, Any],
    service: InboundMessageService,
) -> WebhookProcessResponse:
    settings = get_settings()
    if settings.meta_app_secret:
        body = await request.body()
        sig = request.headers.get("x-hub-signature-256", "")
        if not verify_meta_signature(body=body, signature_header=sig, app_secret=settings.meta_app_secret):
            raise ForbiddenError(message="Invalid webhook signature", code="invalid_signature")
    normalized = parse_whatsapp_payload(payload)
    if normalized is None:
        logger.info(
            "whatsapp_webhook_ignored",
            extra={
                "event": "whatsapp_webhook_ignored",
                "reason": "from_me_or_no_text",
                "channel": Channel.WHATSAPP.value,
            },
        )
        return WebhookProcessResponse(
            status="processed",
            action="ignored_event",
            conversation_id="",
            inbound_message_id="",
            outbound_message_id=None,
            template_key=None,
            handoff=False,
        )
    raw_timestamp = (normalized.metadata or {}).get("messageTimestamp")
    if raw_timestamp is not None:
        try:
            ts_value = float(raw_timestamp)
            # Evolution may send milliseconds in some payloads.
            if ts_value > 1_000_000_000_000:
                ts_value = ts_value / 1000.0
            now_ts = datetime.now(UTC).timestamp()
            if (now_ts - ts_value) > 300:
                raise ForbiddenError(message="Stale webhook event", code="stale_webhook_event")
        except (TypeError, ValueError):
            # Backward compatibility: invalid timestamp does not block processing.
            pass
    # P0-3: Validate company_id against registered users
    from sqlalchemy import select as sa_select

    from app.domain.models import User

    db = service.session
    company_exists = db.scalar(sa_select(User.id).where(User.company_id == normalized.company_id).limit(1))
    if company_exists is None:
        logger.warning(
            "webhook_unknown_company",
            extra={
                "event": "webhook_unknown_company",
                "company_id": normalized.company_id,
                "channel": Channel.WHATSAPP.value,
            },
        )
        raise ForbiddenError(message="Unknown company", code="unknown_company")
    set_log_context(
        company_id=normalized.company_id,
        contact_id=normalized.contact_id,
        message_id=normalized.message_id,
    )
    logger.info(
        "whatsapp_webhook_received",
        extra={
            "event": "whatsapp_webhook_received",
            "company_id": normalized.company_id,
            "contact_id": normalized.contact_id,
            "message_id": normalized.message_id,
            "channel": Channel.WHATSAPP.value,
        },
    )

    result = await service.process(
        InboundMessageCommand(
            company_id=normalized.company_id,
            channel=Channel.WHATSAPP,
            contact_id=normalized.contact_id,
            external_message_id=normalized.message_id,
            text=normalized.text,
            raw_payload=normalized.model_dump(mode="json"),
            external_thread_id=normalized.thread_id,
        )
    )
    return WebhookProcessResponse.from_service_result(result)
