"""Flow Engine – executes automation flows step-by-step.

The engine reads `AutomationFlow.steps` (a JSON list of step dicts) and keeps
execution state inside `Session.state` under the following keys:

    flow_id          – UUID of the active flow
    current_step     – integer index into the steps list
    waiting_for      – None | "user_reply" | "delay"
    collected_data   – dict accumulated during the flow
    flow_started_at  – ISO timestamp

Each step dict follows `FlowStepSchema` from admin_automations.py and can
include:
  type       – one of FlowStepType values
  config     – type-specific payload (text, buttons, media_url, etc.)
  next_step  – explicit jump (int index), None = +1
  on_response – mapping from button-id / text to step index for branching
"""

from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy.sql import func

from app.core.config import get_settings
from app.core.security import is_safe_url
from app.domain.models import (
    Appointment,
    AutomationFlow,
    CatalogItem,
    Channel,
    Conversation,
    Coupon,
    CouponRedemption,
    FlowStatus,
    FlowStepType,
    Lead,
    MessageDirection,
)
from app.repositories.message_repository import MessageRepository
from app.repositories.session_repository import SessionRepository

logger = logging.getLogger(__name__)

VAR_RE = re.compile(r"\{\{(\w+)\}\}")
DATE_TOKEN_RE = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
TIME_TOKEN_RE = re.compile(r"\b(?:[01]?\d|2[0-3])(?::[0-5]\d)?\s*h?\b")

DATE_HINT_WORDS = {
    "hoje",
    "amanha",
    "amanhã",
    "segunda",
    "terca",
    "terça",
    "quarta",
    "quinta",
    "sexta",
    "sabado",
    "sábado",
    "domingo",
    "manha",
    "manhã",
    "tarde",
    "noite",
}

TERMINAL_TEXT_HINTS = (
    "quando quiser",
    "qualquer coisa, e so chamar",
    "qualquer coisa e so chamar",
    "é só me chamar",
    "e so me chamar",
    "até logo",
    "ate logo",
)

CATALOG_RESTART_HINTS = {
    "oi",
    "ola",
    "menu",
    "inicio",
    "início",
    "reiniciar",
    "comecar",
    "começar",
    "menu principal",
}


class MessageSender(Protocol):
    """Sender protocol extended with interactive methods."""

    async def send_text(
        self,
        *,
        company_id: str,
        contact_id: str,
        text: str,
        reply_to_message_id: str | None = None,
    ) -> Any: ...

    async def send_buttons(
        self,
        *,
        company_id: str,
        contact_id: str,
        body_text: str,
        buttons: list[dict[str, str]],
        header: str | None = None,
        footer: str | None = None,
    ) -> Any: ...

    async def send_list(
        self,
        *,
        company_id: str,
        contact_id: str,
        body_text: str,
        button_text: str,
        sections: list[dict],
        header: str | None = None,
        footer: str | None = None,
    ) -> Any: ...

    async def send_media(
        self,
        *,
        company_id: str,
        contact_id: str,
        media_type: str,
        media_url: str,
        caption: str = "",
    ) -> Any: ...


class FlowEngine:
    """Stateful flow executor that is async-safe."""

    def __init__(
        self,
        *,
        db: DbSession,
        sender: MessageSender,
        company_id: str,
        channel: Channel,
        contact_id: str,
        conversation_id: uuid.UUID,
    ) -> None:
        self.db = db
        self.sender = sender
        self.company_id = company_id
        self.channel = channel
        self.contact_id = contact_id
        self.conversation_id = conversation_id
        self.session_repo = SessionRepository(db)
        self.message_repo = MessageRepository(db)
        self.settings = get_settings()

    # ── public entry-points ─────────────────────────────────────────

    def is_in_flow(self, session_state: dict) -> bool:
        return bool(session_state.get("flow_id"))

    async def handle_inbound(
        self,
        *,
        session,  # domain Session ORM object
        inbound_text: str | None,
        raw_payload: dict,
    ) -> bool:
        """Process an inbound message inside an active flow.

        Returns True if the flow handled the message (caller should NOT
        fall through to template routing).
        """
        state: dict = dict(session.state or {})
        if not self.is_in_flow(state):
            return False

        flow = self._load_flow(state["flow_id"])
        if flow is None:
            # flow was deleted while session active – clean up
            self._clear_flow_state(session)
            return False

        steps: list[dict] = flow.steps or []
        current_idx = state.get("current_step", 0)
        collected = state.get("collected_data", {})

        if current_idx >= len(steps):
            self._clear_flow_state(session)
            return False

        step = steps[current_idx]
        step_type = str(step.get("type", "") or "").strip().lower()

        # If we're waiting for user input, process the response
        if state.get("waiting_for") == "user_reply":
            if step_type == FlowStepType.SEND_CATALOG.value:
                if self._is_catalog_restart_request(inbound_text):
                    profile_memory = state.get("profile_memory")
                    state["current_step"] = 0
                    state["waiting_for"] = None
                    state["collected_data"] = dict(profile_memory) if isinstance(profile_memory, dict) else {}
                    state.pop("_catalog_context", None)
                    self.session_repo.update_state(session, state)
                    await self._execute_from(session, flow, state)
                    return True

                try:
                    catalog_resolution = await self._resolve_catalog_reply(
                        step=step,
                        current_idx=current_idx,
                        inbound_text=inbound_text,
                        state=state,
                        collected=collected,
                    )
                except Exception:
                    flow_step = f"{current_idx}:{self._catalog_view(step.get('config', {}))}"
                    logger.exception(
                        "flow_catalog_reply_error",
                        extra={
                            "event": "flow_catalog_reply_error",
                            "company_id": self.company_id,
                            "conversation_id": str(self.conversation_id),
                            "contact_id": self.contact_id,
                            "flow_step": flow_step,
                        },
                    )
                    await self._send_and_log_safe(
                        text="Deu um erro aqui 😅 Me manda a opção de novo, por favor.",
                        event_name="flow_catalog_reply_error_prompt",
                        extra={"flow_step": flow_step},
                    )
                    state["current_step"] = current_idx
                    state["waiting_for"] = "user_reply"
                    state["collected_data"] = collected
                    self.session_repo.update_state(session, state)
                    return True
                if catalog_resolution["status"] == "restart":
                    state["current_step"] = current_idx
                    state["waiting_for"] = None
                    state["collected_data"] = catalog_resolution["collected"]
                    self.session_repo.update_state(session, state)
                    await self._execute_from(session, flow, state)
                    return True
                if catalog_resolution["status"] == "stay":
                    state["current_step"] = current_idx
                    state["waiting_for"] = "user_reply"
                    state["collected_data"] = catalog_resolution["collected"]
                    self.session_repo.update_state(session, state)
                    return True

                state["waiting_for"] = None
                state["current_step"] = int(catalog_resolution["next_idx"])
                state["collected_data"] = catalog_resolution["collected"]
                self.session_repo.update_state(session, state)
                await self._execute_from(session, flow, state)
                return True

            if step_type == FlowStepType.ASK_QUESTION.value:
                is_valid, error_text = self._validate_question_answer(step=step, user_text=inbound_text)
                if not is_valid:
                    await self._send_and_log(text=error_text)
                    state["current_step"] = current_idx
                    state["waiting_for"] = "user_reply"
                    self.session_repo.update_state(session, state)
                    return True

            next_idx = self._resolve_branch(step, inbound_text, current_idx)
            collected = self._collect_user_input(step, inbound_text, collected)
            self._remember_profile_from_question(step=step, collected=collected, state=state)

            # Save branch context so _next_step can skip sibling branches
            on_response = step.get("on_response")
            if on_response:
                branch_targets = [int(v) for v in on_response.values()]
                state["_branch_targets"] = branch_targets
                state["_branch_end"] = max(branch_targets) + 1

            state["waiting_for"] = None
            state["current_step"] = next_idx
            state["collected_data"] = collected
            self.session_repo.update_state(session, state)
            # Execute from the new step
            await self._execute_from(session, flow, state)
            return True

        # Otherwise just execute the current step
        await self._execute_from(session, flow, state)
        return True

    async def start_flow(
        self,
        *,
        session,
        flow_id: uuid.UUID,
    ) -> bool:
        """Begin a flow for the given session. Returns False if flow not found."""
        flow = self._load_flow(flow_id)
        if flow is None or not self._is_active_status(getattr(flow, "status", None)):
            return False

        state: dict = dict(session.state or {})
        state["flow_id"] = str(flow.id)
        state["current_step"] = 0
        state["waiting_for"] = None
        profile_memory = state.get("profile_memory")
        state["collected_data"] = dict(profile_memory) if isinstance(profile_memory, dict) else {}
        state["flow_started_at"] = datetime.now(UTC).isoformat()
        self.session_repo.update_state(session, state)

        await self._execute_from(session, flow, state)
        return True

    # ── trigger matching ────────────────────────────────────────────

    def find_trigger_flow(self, text: str | None) -> AutomationFlow | None:
        """Find an active flow whose trigger_keywords match the inbound text."""
        if not text:
            return None

        text_lower = text.strip().lower()
        flows = (
            self.db.query(AutomationFlow)
            .filter(
                AutomationFlow.company_id == self.company_id,
                func.lower(AutomationFlow.status) == FlowStatus.ACTIVE.value,
            )
            .all()
        )
        for flow in flows:
            keywords = flow.trigger_keywords or []
            for kw in keywords:
                if kw.strip().lower() == text_lower:
                    return flow
        return None

    @staticmethod
    def _is_active_status(value: object) -> bool:
        if isinstance(value, FlowStatus):
            return value == FlowStatus.ACTIVE
        token = str(value or "").strip()
        if not token:
            return False
        if token.startswith("FlowStatus."):
            token = token.split(".", 1)[1]
        return token.upper() == "ACTIVE" or token.lower() == FlowStatus.ACTIVE.value

    # ── internal execution loop ─────────────────────────────────────

    _MAX_ENGINE_ITERATIONS = 50
    _MAX_CUMULATIVE_DELAY = 60  # seconds

    async def _execute_from(self, session, flow: AutomationFlow, state: dict) -> None:
        """Execute steps starting from state['current_step'] until we need input or end."""
        steps: list[dict] = flow.steps or []
        max_iterations = min(len(steps) + 5, self._MAX_ENGINE_ITERATIONS)
        cumulative_delay = 0.0

        for _ in range(max_iterations):
            idx = state.get("current_step", 0)
            if idx >= len(steps):
                self._clear_flow_state(session)
                return

            step = steps[idx]
            step_type = str(step.get("type", "") or "").strip().lower()
            config: dict = step.get("config", {})
            collected = state.get("collected_data", {})

            if step_type == FlowStepType.SEND_MESSAGE.value:
                text = self._personalize(config.get("text", ""), collected)
                await self._send_and_log(text=text)
                if self._should_end_after_send_message(step=step, state=state, rendered_text=text):
                    self._clear_flow_state(session)
                    return
                state["current_step"] = self._next_step(step, idx, state)
                self.session_repo.update_state(session, state)

            elif step_type == FlowStepType.SEND_BUTTONS.value:
                body = self._personalize(config.get("text", ""), collected)
                buttons = config.get("buttons", [])
                if hasattr(self.sender, "send_buttons"):
                    result = await self.sender.send_buttons(
                        company_id=self.company_id,
                        contact_id=self.contact_id,
                        body_text=body,
                        buttons=buttons,
                        header=config.get("header"),
                        footer=config.get("footer"),
                    )
                    if getattr(result, "status", "") == "fallback_text":
                        logger.warning(
                            "flow_buttons_interactive_fallback_text",
                            extra={
                                "event": "flow_buttons_interactive_fallback_text",
                                "company_id": self.company_id,
                                "conversation_id": str(self.conversation_id),
                                "contact_id": self.contact_id,
                                "flow_step": f"{idx}:send_buttons",
                                "status_code": getattr(result, "status_code", None),
                            },
                        )
                else:
                    fallback = [body]
                    fallback.extend(
                        [f"{i}. {btn.get('title', btn.get('id', 'Opcao'))}" for i, btn in enumerate(buttons, 1)]
                    )
                    await self._send_and_log(text="\n".join(fallback))
                # Wait for user to pick a button
                state["current_step"] = idx
                state["waiting_for"] = "user_reply"
                self.session_repo.update_state(session, state)
                return

            elif step_type == FlowStepType.SEND_LIST.value:
                body = self._personalize(config.get("text", ""), collected)
                if hasattr(self.sender, "send_list"):
                    result = await self.sender.send_list(
                        company_id=self.company_id,
                        contact_id=self.contact_id,
                        body_text=body,
                        button_text=config.get("button_text", "Ver opções"),
                        sections=config.get("sections", []),
                        header=config.get("header"),
                        footer=config.get("footer"),
                    )
                    if getattr(result, "status", "") == "fallback_text":
                        logger.warning(
                            "flow_list_interactive_fallback_text",
                            extra={
                                "event": "flow_list_interactive_fallback_text",
                                "company_id": self.company_id,
                                "conversation_id": str(self.conversation_id),
                                "contact_id": self.contact_id,
                                "flow_step": f"{idx}:send_list",
                                "status_code": getattr(result, "status_code", None),
                            },
                        )
                else:
                    fallback = [body]
                    idx_num = 1
                    for section in config.get("sections") or []:
                        for row in section.get("rows") or []:
                            fallback.append(f"{idx_num}. {row.get('title', row.get('id', 'Opcao'))}")
                            idx_num += 1
                    await self._send_and_log(text="\n".join(fallback))
                state["current_step"] = idx
                state["waiting_for"] = "user_reply"
                self.session_repo.update_state(session, state)
                return

            elif step_type == FlowStepType.ASK_QUESTION.value:
                autofill_value = self._resolve_question_autofill(
                    config=config,
                    collected=collected,
                    state=state,
                )
                if autofill_value is not None:
                    variable = str(config.get("variable") or "").strip()
                    if variable:
                        collected[variable] = autofill_value
                        canonical = self._canonical_profile_field(variable, state)
                        if canonical and not collected.get(canonical):
                            collected[canonical] = autofill_value
                        state["collected_data"] = collected
                    state["current_step"] = self._next_step(step, idx, state)
                    self.session_repo.update_state(session, state)
                    continue

                question = self._personalize(config.get("text", ""), collected)
                await self._send_and_log(text=question)
                state["current_step"] = idx
                state["waiting_for"] = "user_reply"
                self.session_repo.update_state(session, state)
                return

            elif step_type == FlowStepType.CAPTURE_LEAD.value:
                self._capture_lead(collected, config)
                self._remember_profile_from_capture(config=config, collected=collected, state=state)
                state["current_step"] = self._next_step(step, idx, state)
                self.session_repo.update_state(session, state)

            elif step_type == FlowStepType.SEND_CATALOG.value:
                try:
                    wait_for_reply = await self._send_catalog(
                        config=config,
                        collected=collected,
                        state=state,
                        step=step,
                        current_idx=idx,
                    )
                except Exception:
                    flow_step = f"{idx}:{self._catalog_view(config)}"
                    logger.exception(
                        "flow_catalog_step_error",
                        extra={
                            "event": "flow_catalog_step_error",
                            "company_id": self.company_id,
                            "conversation_id": str(self.conversation_id),
                            "contact_id": self.contact_id,
                            "flow_step": flow_step,
                        },
                    )
                    state["current_step"] = idx
                    state["waiting_for"] = "user_reply"
                    state["collected_data"] = collected
                    state.pop("_catalog_context", None)
                    self.session_repo.update_state(session, state)
                    await self._send_and_log_safe(
                        text="Tive um erro para abrir essa parte 😅 Vou te mostrar as opções de novo.",
                        event_name="flow_catalog_step_error_recovered",
                        extra={
                            "flow_step": flow_step,
                        },
                    )
                    return
                if wait_for_reply:
                    state["current_step"] = idx
                    state["waiting_for"] = "user_reply"
                    self.session_repo.update_state(session, state)
                    return

                state["current_step"] = self._next_step(step, idx, state)
                self.session_repo.update_state(session, state)

            elif step_type == FlowStepType.SEND_COUPON.value:
                await self._send_coupon(config, collected)
                state["current_step"] = self._next_step(step, idx, state)
                self.session_repo.update_state(session, state)

            elif step_type == FlowStepType.SCHEDULE.value:
                self._schedule_appointment(config, collected)
                state["current_step"] = self._next_step(step, idx, state)
                self.session_repo.update_state(session, state)

            elif step_type == FlowStepType.DELAY.value:
                delay_seconds = min(config.get("seconds", self.settings.flow_default_delay_seconds), 30)
                cumulative_delay += delay_seconds
                if cumulative_delay > self._MAX_CUMULATIVE_DELAY:
                    logger.warning(
                        "flow_cumulative_delay_exceeded",
                        extra={
                            "event": "flow_cumulative_delay_exceeded",
                            "company_id": self.company_id,
                            "total_delay": cumulative_delay,
                        },
                    )
                    self._clear_flow_state(session)
                    return
                await asyncio.sleep(delay_seconds)
                state["current_step"] = self._next_step(step, idx, state)
                self.session_repo.update_state(session, state)

            elif step_type == FlowStepType.CONDITION.value:
                variable = config.get("variable", "")
                expected = config.get("equals", "")
                actual = str(collected.get(variable, "")).strip().lower()
                if actual == str(expected).strip().lower():
                    state["current_step"] = config.get("then_step", self._next_step(step, idx, state))
                else:
                    state["current_step"] = config.get("else_step", self._next_step(step, idx, state))
                self.session_repo.update_state(session, state)

            elif step_type == FlowStepType.HANDOFF.value:
                text = config.get("text", "Transferindo para um atendente...")
                await self._send_and_log(text=self._personalize(text, collected))
                self._clear_flow_state(session)
                # Caller (InboundMessageService) should check for handoff flag
                session_state = dict(session.state or {})
                session_state["handoff_requested"] = True
                self.session_repo.update_state(session, session_state)
                return

            elif step_type == FlowStepType.HTTP_REQUEST.value:
                await self._run_http_request(config, collected)
                state["collected_data"] = collected
                state["current_step"] = self._next_step(step, idx, state)
                self.session_repo.update_state(session, state)

            else:
                logger.warning("flow_unknown_step_type", extra={"step_type": step_type})
                state["current_step"] = self._next_step(step, idx, state)
                self.session_repo.update_state(session, state)

    # ── helpers ─────────────────────────────────────────────────────

    def _load_flow(self, flow_id: str | uuid.UUID) -> AutomationFlow | None:
        flow_uuid: uuid.UUID
        if isinstance(flow_id, uuid.UUID):
            flow_uuid = flow_id
        else:
            try:
                flow_uuid = uuid.UUID(str(flow_id))
            except (TypeError, ValueError):
                return None
        return (
            self.db.query(AutomationFlow)
            .filter(AutomationFlow.id == flow_uuid, AutomationFlow.company_id == self.company_id)
            .first()
        )

    def _clear_flow_state(self, session) -> None:
        state = dict(session.state or {})
        for key in (
            "flow_id",
            "current_step",
            "waiting_for",
            "collected_data",
            "flow_started_at",
            "_branch_targets",
            "_branch_end",
            "_catalog_context",
        ):
            state.pop(key, None)
        self.session_repo.update_state(session, state)
        self.db.flush()

    @staticmethod
    def _next_step(step: dict, current: int, state: dict | None = None) -> int:
        ns = step.get("next_step")
        if ns is not None:
            return int(ns)
        # If inside a branch context, skip sibling branch targets
        if state:
            targets = state.get("_branch_targets", [])
            branch_end = state.get("_branch_end")
            if branch_end is not None and (current + 1) in targets:
                state.pop("_branch_targets", None)
                state.pop("_branch_end", None)
                return branch_end
        return current + 1

    @staticmethod
    def _resolve_branch(step: dict, user_text: str | None, current: int) -> int:
        on_response: dict | None = step.get("on_response")
        if on_response and user_text:
            text_lower = user_text.strip().lower()

            # Direct match: key (button id or title) == user text
            for key, target in on_response.items():
                if key.strip().lower() == text_lower:
                    return int(target)

            # Collect all interactive options (buttons + list rows)
            buttons = step.get("config", {}).get("buttons", [])
            sections = step.get("config", {}).get("sections", [])
            all_options: list[dict] = []
            all_options.extend(buttons)
            for s in sections:
                all_options.extend(s.get("rows", []))

            # Reverse lookup: user sent button title → find button id → check on_response
            for opt in all_options:
                opt_title = (opt.get("title") or "").strip().lower()
                opt_id = opt.get("id", "")
                if opt_title == text_lower and opt_id in on_response:
                    return int(on_response[opt_id])

            # Check for numbered selection (1, 2, 3...)
            if user_text.strip().isdigit():
                num = int(user_text.strip())
                if 1 <= num <= len(all_options):
                    option_id = all_options[num - 1].get("id", "")
                    if option_id in on_response:
                        return int(on_response[option_id])

        next_s = step.get("next_step")
        return int(next_s) if next_s is not None else current + 1

    @staticmethod
    def _collect_user_input(step: dict, user_text: str | None, collected: dict) -> dict:
        var = step.get("config", {}).get("variable")
        if var and user_text:
            collected[var] = user_text.strip()
        return collected

    @staticmethod
    def _memory_fields(state: dict) -> set[str]:
        raw = state.get("memory_fields")
        if isinstance(raw, list):
            fields = {str(item or "").strip().lower() for item in raw if str(item or "").strip()}
            if fields:
                return fields
        return {"name", "phone", "email", "interest"}

    @staticmethod
    def _memory_enabled(state: dict) -> bool:
        value = state.get("memory_enabled")
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            token = value.strip().lower()
            if token in {"false", "0", "off", "nao", "não"}:
                return False
            if token in {"true", "1", "on", "sim"}:
                return True
        return True

    @staticmethod
    def _memory_ttl_days(state: dict) -> int:
        raw = state.get("memory_ttl_days")
        try:
            value = int(raw)
        except (TypeError, ValueError):
            value = 90
        return value if value > 0 else 90

    @classmethod
    def _canonical_profile_field(cls, variable: str, state: dict) -> str | None:
        token = cls._catalog_sort_key(variable or "")
        if not token:
            return None

        mapped: str | None = None
        if token in {"name", "nome", "username", "user_name"} or "name" in token or "nome" in token:
            mapped = "name"
        elif any(part in token for part in ("phone", "telefone", "celular", "whatsapp")):
            mapped = "phone"
        elif "email" in token:
            mapped = "email"
        elif any(part in token for part in ("interest", "interesse", "intent", "intencao", "intenção")):
            mapped = "interest"

        if mapped and mapped in cls._memory_fields(state):
            return mapped
        return None

    def _resolve_question_autofill(self, *, config: dict, collected: dict, state: dict) -> str | None:
        if not self._memory_enabled(state):
            return None
        if self._to_bool(config.get("ask_always"), False):
            return None

        variable = str(config.get("variable") or "").strip()
        if not variable:
            return None

        canonical = self._canonical_profile_field(variable, state)
        if not canonical:
            return None

        existing = collected.get(variable)
        if isinstance(existing, str) and existing.strip():
            return existing.strip()

        profile_memory = state.get("profile_memory")
        if isinstance(profile_memory, dict):
            remembered = profile_memory.get(canonical)
            if isinstance(remembered, str) and remembered.strip():
                logger.info(
                    "memory_hit",
                    extra={
                        "event": "memory_hit",
                        "company_id": self.company_id,
                        "conversation_id": str(self.conversation_id),
                        "field": canonical,
                    },
                )
                return remembered.strip()

        logger.info(
            "memory_miss",
            extra={
                "event": "memory_miss",
                "company_id": self.company_id,
                "conversation_id": str(self.conversation_id),
                "field": canonical,
            },
        )
        return None

    def _remember_profile_from_question(self, *, step: dict, collected: dict, state: dict) -> None:
        variable = str(step.get("config", {}).get("variable") or "").strip()
        if not variable:
            return
        value = collected.get(variable)
        if not isinstance(value, str) or not value.strip():
            return
        canonical = self._canonical_profile_field(variable, state)
        if not canonical:
            return
        normalized_value = value.strip()
        if not collected.get(canonical):
            collected[canonical] = normalized_value
        self._persist_profile_memory(state=state, updates={canonical: normalized_value})

    def _remember_profile_from_capture(self, *, config: dict, collected: dict, state: dict) -> None:
        allowed = self._memory_fields(state)
        candidates = {
            "name": [config.get("name_var"), "name", "nome", "user_name"],
            "phone": [config.get("phone_var"), "phone", "telefone", "whatsapp", "user_phone"],
            "email": [config.get("email_var"), "email", "user_email"],
            "interest": [config.get("interest_var"), "interest", "interesse", "product_interest"],
        }
        updates: dict[str, str] = {}
        for field, keys in candidates.items():
            if field not in allowed:
                continue
            for key in keys:
                variable = str(key or "").strip()
                if not variable:
                    continue
                raw_value = collected.get(variable)
                if isinstance(raw_value, str) and raw_value.strip():
                    normalized_value = raw_value.strip()
                    updates[field] = normalized_value
                    if not collected.get(field):
                        collected[field] = normalized_value
                    break
        self._persist_profile_memory(state=state, updates=updates)

    def _persist_profile_memory(self, *, state: dict, updates: dict[str, str]) -> None:
        if not updates or not self._memory_enabled(state):
            return

        allowed = self._memory_fields(state)
        filtered = {
            key: value.strip()
            for key, value in updates.items()
            if key in allowed and isinstance(value, str) and value.strip()
        }
        if not filtered:
            return

        conversation = (
            self.db.query(Conversation)
            .filter(
                Conversation.id == self.conversation_id,
                Conversation.company_id == self.company_id,
            )
            .first()
        )
        if conversation is None:
            return

        profile = dict(conversation.contact_profile or {})
        profile.update(filtered)
        now = datetime.now(UTC)
        profile["memory_updated_at"] = now.isoformat()
        profile["memory_expires_at"] = (now + timedelta(days=self._memory_ttl_days(state))).isoformat()
        conversation.contact_profile = profile
        flag_modified(conversation, "contact_profile")
        self.db.add(conversation)

        profile_memory = dict(state.get("profile_memory") or {})
        profile_memory.update(filtered)
        state["profile_memory"] = profile_memory
        logger.info(
            "memory_saved",
            extra={
                "event": "memory_saved",
                "company_id": self.company_id,
                "conversation_id": str(self.conversation_id),
                "memory_fields": sorted(filtered.keys()),
            },
        )

    def _validate_question_answer(self, *, step: dict, user_text: str | None) -> tuple[bool, str]:
        text = (user_text or "").strip()
        config = step.get("config", {}) if isinstance(step.get("config"), dict) else {}
        variable = str(config.get("variable") or "").strip().lower()
        default_error = "Me diz só um dia/data ou horário, combinado? Ex: hoje 16h 😊"

        if not text:
            return False, config.get("error_message", "Não entendi 😅 Pode me responder de novo?")

        validation = config.get("validation")
        if isinstance(validation, dict):
            pattern = validation.get("regex")
            error_message = str(validation.get("error_message") or default_error)
            if pattern:
                pattern_str = str(pattern)
                if len(pattern_str) > 200:
                    logger.warning("flow_regex_too_long", extra={"regex_len": len(pattern_str)})
                else:
                    try:
                        if not re.search(pattern_str, text[:500], flags=re.IGNORECASE):
                            return False, error_message
                    except re.error:
                        logger.warning("flow_invalid_validation_regex", extra={"regex": pattern_str})
        elif isinstance(validation, str) and validation.lower() == "date_like":
            if not self._is_date_like(text):
                return False, default_error

        if self._is_date_variable(variable) and not self._is_date_like(text):
            return False, default_error

        return True, ""

    @staticmethod
    def _is_terminal_copy(text: str) -> bool:
        lowered = (text or "").strip().lower()
        return any(hint in lowered for hint in TERMINAL_TEXT_HINTS)

    def _should_end_after_send_message(
        self,
        *,
        step: dict,
        state: dict,
        rendered_text: str,
    ) -> bool:
        config = step.get("config", {}) if isinstance(step.get("config"), dict) else {}
        if bool(config.get("terminal")):
            return True
        if step.get("next_step") is not None:
            return False

        # Safety heuristic for old imported flows: if this is a branch result
        # and the copy is clearly a goodbye, don't fall through to fallback/menu.
        branch_targets = state.get("_branch_targets")
        if isinstance(branch_targets, list) and branch_targets and self._is_terminal_copy(rendered_text):
            return True
        return False

    @staticmethod
    def _is_date_variable(variable: str) -> bool:
        if not variable:
            return False
        return any(token in variable for token in ("date", "day", "time", "horario", "hora"))

    @staticmethod
    def _is_date_like(text: str) -> bool:
        lowered = text.lower().strip()
        if DATE_TOKEN_RE.search(lowered):
            return True
        if TIME_TOKEN_RE.search(lowered):
            return True
        if any(token in lowered for token in DATE_HINT_WORDS):
            return True
        return False

    _INTERNAL_VARS = frozenset(
        {
            "flow_id",
            "current_step",
            "waiting_for",
            "flow_started_at",
            "_branch_targets",
            "_branch_end",
            "_catalog_context",
            "memory_enabled",
            "memory_ttl_days",
            "memory_fields",
            "profile_memory",
            "handoff_requested",
        }
    )

    def _personalize(self, text: str, collected: dict) -> str:
        def replacer(m):
            key = m.group(1)
            if key in self._INTERNAL_VARS:
                return m.group(0)  # leave placeholder unexpanded
            return collected.get(key, m.group(0))

        return VAR_RE.sub(replacer, text)

    _BLOCKED_HEADERS = frozenset(
        {
            "host",
            "x-forwarded-for",
            "x-real-ip",
            "x-forwarded-host",
            "x-forwarded-proto",
            "transfer-encoding",
            "te",
            "trailer",
        }
    )

    async def _run_http_request(self, config: dict, collected: dict) -> None:
        """Call an external HTTP API and store the result in collected_data."""
        import httpx

        url = self._personalize(config.get("url", ""), collected)
        method = config.get("method", "GET").upper()
        raw_headers = config.get("headers") or {}
        headers = {k: v for k, v in raw_headers.items() if k.lower() not in self._BLOCKED_HEADERS}
        body_template = config.get("body", "") or ""
        body = self._personalize(body_template, collected) if body_template else None
        response_path = config.get("response_path", "")
        response_variable = config.get("response_variable", "")

        if not url or not response_variable:
            logger.warning("http_request_missing_config", extra={"url": url, "var": response_variable})
            return

        if not is_safe_url(url):
            logger.warning("http_request_blocked_ssrf", extra={"url": url})
            collected[response_variable] = ""
            return

        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                req_kwargs: dict[str, Any] = {"headers": headers}
                if body and method in ("POST", "PUT", "PATCH"):
                    req_kwargs["content"] = body
                    if "content-type" not in {k.lower() for k in headers}:
                        req_kwargs["headers"] = {**headers, "Content-Type": "application/json"}

                response = await client.request(method, url, **req_kwargs)
                response.raise_for_status()
                data = response.json()

            # Extract value using dot-notation path (e.g. "data.city" or "USDBRL.bid")
            value = data
            if response_path:
                for key in response_path.split("."):
                    if isinstance(value, dict):
                        value = value.get(key, "")
                    elif isinstance(value, list):
                        try:
                            value = value[int(key)]
                        except (IndexError, ValueError):
                            value = ""
                            break
                    else:
                        value = ""
                        break

            collected[response_variable] = str(value) if value is not None else ""
            logger.info("http_request_ok", extra={"url": url, "var": response_variable, "value": str(value)[:100]})

        except Exception as exc:
            logger.warning("http_request_failed", extra={"url": url, "error": str(exc)})
            collected[response_variable] = ""

    async def _send_and_log(self, *, text: str) -> None:
        result = await self.sender.send_text(
            company_id=self.company_id,
            contact_id=self.contact_id,
            text=text,
        )
        self.message_repo.create(
            company_id=self.company_id,
            conversation_id=self.conversation_id,
            channel=self.channel,
            direction=MessageDirection.OUTBOUND,
            contact_id=self.contact_id,
            text=text,
            payload={"origin": "flow_engine"},
            status=getattr(result, "status", "sent"),
        )

    async def _send_and_log_safe(
        self,
        *,
        text: str,
        event_name: str,
        extra: dict[str, Any] | None = None,
    ) -> None:
        try:
            await self._send_and_log(text=text)
        except Exception:
            payload = {
                "event": event_name,
                "company_id": self.company_id,
                "conversation_id": str(self.conversation_id),
                "contact_id": self.contact_id,
            }
            if extra:
                payload.update(extra)
            logger.exception(event_name, extra=payload)

    _INTERNAL_COLLECTED_KEYS = frozenset(
        {
            "_branch_targets",
            "_branch_end",
            "_catalog_context",
            "flow_id",
            "profile_memory",
            "memory_enabled",
            "memory_fields",
            "memory_ttl_days",
        }
    )

    def _capture_lead(self, collected: dict, config: dict) -> None:
        name = collected.get(config.get("name_var", "name"), "")
        email = collected.get(config.get("email_var", "email"), "")
        phone = collected.get(config.get("phone_var", "phone"), self.contact_id)
        interest = collected.get(config.get("interest_var", "interest"), "")

        safe_extra = {k: v for k, v in collected.items() if k not in self._INTERNAL_COLLECTED_KEYS}
        lead = Lead(
            company_id=self.company_id,
            contact_id=self.contact_id,
            name=name or None,
            email=email or None,
            phone=phone or None,
            interest=interest or None,
            channel=self.channel,
            source_flow=f"flow:{collected.get('flow_id', '')}",
            extra_data=safe_extra,
            conversation_id=self.conversation_id,
        )
        self.db.add(lead)
        logger.info(
            "lead_captured_by_flow",
            extra={
                "event": "lead_captured_by_flow",
                "company_id": self.company_id,
                "contact_id": self.contact_id,
            },
        )

    async def _send_catalog(
        self,
        config: dict,
        collected: dict,
        *,
        state: dict | None = None,
        step: dict | None = None,
        current_idx: int | None = None,
    ) -> bool:
        """Send catalog content.

        Returns True when the step should wait for user reply.
        """
        view = self._catalog_view(config)

        # Legacy mode keeps existing behavior (single text block).
        if view == "legacy":
            await self._send_catalog_legacy(config=config)
            if state is not None:
                state.pop("_catalog_context", None)
            return False

        if view == "product_detail":
            await self._send_catalog_product_detail(config=config, collected=collected)
            if state is not None:
                state.pop("_catalog_context", None)
            return False

        if view in {"categories", "products"} and state is not None and step is not None and current_idx is not None:
            wait_for_reply = await self._send_catalog_interactive(
                config=config,
                collected=collected,
                state=state,
                step=step,
                current_idx=current_idx,
            )
            return wait_for_reply

        # Safety fallback for malformed imported steps.
        await self._send_catalog_legacy(config=config)
        return False

    async def _send_catalog_legacy(self, *, config: dict) -> None:
        category = str(config.get("category") or "").strip() or None
        show_only_active = self._to_bool(config.get("show_only_active"), True)
        promotions_only = self._to_bool(config.get("promotions_only"), False)
        items = self._catalog_items_for_config(
            show_only_active=show_only_active,
            promotions_only=promotions_only,
        )
        if category:
            items = [
                item
                for item in items
                if self._catalog_matches_category(
                    selected_category=category,
                    item_category=item.category,
                )
            ]
        items = items[:10]

        if not items:
            await self._send_and_log(text="No momento não temos itens disponíveis.")
            return

        text_parts = ["🏷️ *Promoções*\n" if promotions_only else "📦 *Catálogo*\n"]
        for i, item in enumerate(items, 1):
            line = f"{i}. *{item.name}*"
            if item.price:
                line += f" – R$ {item.price}"
            if item.description:
                line += f"\n   {item.description}"
            text_parts.append(line)

        await self._send_and_log(text="\n".join(text_parts))

    async def _send_catalog_interactive(
        self,
        *,
        config: dict,
        collected: dict,
        state: dict,
        step: dict,
        current_idx: int,
    ) -> bool:
        view = self._catalog_view(config)
        interactive = self._to_bool(config.get("interactive"), True)
        if not interactive:
            await self._send_catalog_legacy(config=config)
            return False

        show_only_active = self._to_bool(config.get("show_only_active"), True)
        promotions_only = self._to_bool(config.get("promotions_only"), False)
        page_size = self._catalog_page_size(config.get("page_size"))
        next_idx = self._next_step(step, current_idx, state)
        options: list[dict[str, Any]] = []
        scoped_items = self._catalog_items_for_config(
            show_only_active=show_only_active,
            promotions_only=promotions_only,
        )

        if view == "categories":
            macro_counts: dict[str, int] = {}
            for item in scoped_items:
                macro_label = self._catalog_macro_label(item.category)
                macro_counts[macro_label] = macro_counts.get(macro_label, 0) + 1

            preferred_order = [
                "Camisas",
                "Shorts",
                "Camisetas",
                "Regatas",
                "Calças",
                "Calçados",
                "Acessórios",
                "Promoção",
                "Outros",
            ]
            categories = [label for label in preferred_order if label in macro_counts]
            categories.extend(
                sorted(
                    [label for label in macro_counts if label not in preferred_order],
                    key=self._catalog_sort_key,
                )
            )
            options = [
                {
                    "id": f"cat_{idx + 1}",
                    "title": category[:24],
                    "description": f"{macro_counts.get(category, 0)} itens",
                    "value": category,
                }
                for idx, category in enumerate(categories)
            ]
        elif view == "products":
            category_from = str(config.get("category_from") or "catalog_category").strip()
            selected_category = str(config.get("category") or collected.get(category_from) or "").strip()
            if not selected_category:
                await self._send_and_log_safe(
                    text="Me diz primeiro qual categoria você quer ver 👀",
                    event_name="flow_catalog_missing_category_prompt",
                    extra={"flow_step": f"{current_idx}:{view}"},
                )
                return False

            products = [
                item
                for item in scoped_items
                if self._catalog_matches_category(
                    selected_category=selected_category,
                    item_category=item.category,
                )
            ]
            product_titles = self._catalog_product_option_titles(products)
            options = [
                {
                    "id": f"prod_{item.id}",
                    "title": product_titles.get(str(item.id), self._catalog_compact_title(str(item.name or ""), 24)),
                    "description": self._catalog_product_option_description(item),
                    "value": str(item.id),
                }
                for item in products
            ]

        if not options:
            await self._send_and_log_safe(
                text="No momento não encontrei itens para essa seleção.",
                event_name="flow_catalog_no_options_prompt",
                extra={"flow_step": f"{current_idx}:{view}"},
            )
            return False

        if view == "categories":
            prompt_default = (
                "Perfeito! Escolha uma categoria em promoção:"
                if promotions_only
                else "Perfeito! Escolha uma categoria:"
            )
        else:
            prompt_default = (
                "Boa! Escolha um produto em promoção para ver foto e preço:"
                if promotions_only
                else "Boa! Escolha um produto para ver foto e preço:"
            )
        save_to_default = "catalog_category" if view == "categories" else "catalog_product_id"
        save_to = str(config.get("variable") or save_to_default).strip()
        label_to = str(config.get("label_to") or f"{save_to}_label").strip()
        prompt = self._personalize(str(config.get("text") or prompt_default), collected)

        context = {
            "view": view,
            "save_to": save_to,
            "label_to": label_to,
            "next_step": int(next_idx),
            "page": 0,
            "page_size": page_size,
            "options": options,
            "prompt": prompt,
            "button_text": str(config.get("button_text") or "Abrir opções"),
            "section_title": "Promoções" if promotions_only else "Catálogo",
            "flow_step": f"{current_idx}:{view}",
        }
        state["_catalog_context"] = context
        await self._send_catalog_context_page(context=context)
        return True

    async def _resolve_catalog_reply(
        self,
        *,
        step: dict,
        current_idx: int,
        inbound_text: str | None,
        state: dict,
        collected: dict,
    ) -> dict[str, Any]:
        context = state.get("_catalog_context")
        if not isinstance(context, dict):
            # Defensive recovery: rebuild the same catalog step instead of
            # jumping forward without user selection.
            return {
                "status": "restart",
                "next_idx": current_idx,
                "collected": collected,
            }

        current_rows = context.get("current_rows") or []
        choice = self._resolve_catalog_choice(current_rows=current_rows, user_text=inbound_text)
        if not choice:
            await self._send_and_log_safe(
                text="Não entendi 😅 Escolhe uma opção da lista, por favor.",
                event_name="flow_catalog_invalid_choice_prompt",
                extra={"flow_step": str(context.get("flow_step") or "")},
            )
            return {"status": "stay", "collected": collected}

        choice_id = str(choice.get("id") or "")
        if choice_id == "__more__":
            total_pages = int(context.get("total_pages") or 1)
            context["page"] = min(int(context.get("page", 0)) + 1, max(0, total_pages - 1))
            state["_catalog_context"] = context
            await self._send_catalog_context_page(context=context)
            return {"status": "stay", "collected": collected}

        if choice_id == "__back__":
            context["page"] = max(int(context.get("page", 0)) - 1, 0)
            state["_catalog_context"] = context
            await self._send_catalog_context_page(context=context)
            return {"status": "stay", "collected": collected}

        save_to = str(context.get("save_to") or "").strip()
        if save_to:
            collected[save_to] = choice.get("value")

        label_to = str(context.get("label_to") or "").strip()
        if label_to:
            collected[label_to] = choice.get("title")

        state.pop("_catalog_context", None)
        return {
            "status": "advance",
            "next_idx": int(context.get("next_step", current_idx + 1)),
            "collected": collected,
        }

    async def _send_catalog_context_page(self, *, context: dict[str, Any]) -> None:
        page_rows, total_pages = self._catalog_rows_for_page(context=context)
        context["current_rows"] = page_rows
        context["total_pages"] = total_pages

        body = str(context.get("prompt") or "Escolha uma opção:")
        if total_pages > 1:
            body += f"\nPágina {int(context.get('page', 0)) + 1}/{total_pages}"

        sections = [
            {
                "title": str(context.get("section_title") or "Opções"),
                "rows": [
                    {
                        "id": row["id"],
                        "title": row["title"],
                        "description": row.get("description"),
                    }
                    for row in page_rows
                ],
            }
        ]

        if hasattr(self.sender, "send_list"):
            try:
                result = await self.sender.send_list(
                    company_id=self.company_id,
                    contact_id=self.contact_id,
                    body_text=body,
                    button_text=str(context.get("button_text") or "Ver opções"),
                    sections=sections,
                )
                if getattr(result, "status", "") == "fallback_text":
                    logger.warning(
                        "flow_catalog_interactive_fallback_text",
                        extra={
                            "event": "flow_catalog_interactive_fallback_text",
                            "company_id": self.company_id,
                            "conversation_id": str(self.conversation_id),
                            "contact_id": self.contact_id,
                            "flow_step": str(context.get("flow_step") or ""),
                            "status_code": getattr(result, "status_code", None),
                        },
                    )
                return
            except Exception:
                logger.exception(
                    "flow_catalog_interactive_send_error",
                    extra={
                        "event": "flow_catalog_interactive_send_error",
                        "company_id": self.company_id,
                        "conversation_id": str(self.conversation_id),
                        "contact_id": self.contact_id,
                        "flow_step": str(context.get("flow_step") or ""),
                    },
                )

        # Fallback for channels/senders without list support.
        fallback_lines = [body]
        for idx, row in enumerate(page_rows, 1):
            fallback_lines.append(f"{idx}. {row['title']}")
        await self._send_and_log_safe(
            text="\n".join(fallback_lines),
            event_name="flow_catalog_plaintext_fallback_sent",
            extra={"flow_step": str(context.get("flow_step") or "")},
        )

    @staticmethod
    def _catalog_rows_for_page(*, context: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
        options = list(context.get("options") or [])
        page_size = max(1, int(context.get("page_size") or 8))
        total_pages = max(1, (len(options) + page_size - 1) // page_size)
        current_page = max(0, min(int(context.get("page") or 0), total_pages - 1))
        start = current_page * page_size
        end = start + page_size
        rows = options[start:end]

        paged_rows: list[dict[str, Any]] = [dict(row) for row in rows]
        if total_pages > 1 and current_page > 0:
            paged_rows.append(
                {
                    "id": "__back__",
                    "title": "← Página anterior",
                    "description": None,
                    "value": "__back__",
                }
            )
        if total_pages > 1 and current_page < total_pages - 1:
            paged_rows.append(
                {
                    "id": "__more__",
                    "title": "Ver mais →",
                    "description": None,
                    "value": "__more__",
                }
            )

        context["page"] = current_page
        return paged_rows, total_pages

    @staticmethod
    def _resolve_catalog_choice(*, current_rows: list[dict[str, Any]], user_text: str | None) -> dict[str, Any] | None:
        text = (user_text or "").strip()
        if not text:
            return None
        text_lower = text.lower()

        for row in current_rows:
            if str(row.get("id") or "").strip().lower() == text_lower:
                return row

        for row in current_rows:
            if str(row.get("title") or "").strip().lower() == text_lower:
                return row

        if text.isdigit():
            idx = int(text)
            if 1 <= idx <= len(current_rows):
                return current_rows[idx - 1]

        return None

    async def _send_catalog_product_detail(self, *, config: dict, collected: dict) -> None:
        show_only_active = self._to_bool(config.get("show_only_active"), True)
        promotions_only = self._to_bool(config.get("promotions_only"), False)
        product_from = str(config.get("product_from") or "catalog_product_id").strip()
        raw_product = str(collected.get(product_from) or config.get("product_id") or "").strip()
        item = self._find_catalog_item(
            raw_product=raw_product,
            show_only_active=show_only_active,
            promotions_only=promotions_only,
        )
        if item is None:
            await self._send_and_log(text="Não encontrei esse produto no momento. Quer ver outra opção?")
            return

        text_parts = [f"👕 *{item.name}*"]
        if item.price:
            text_parts.append(f"Preço: R$ {item.price}")
        if item.description:
            text_parts.append(item.description)
        metadata = dict(item.metadata_json or {})
        product_url = str(metadata.get("product_url") or "").strip()
        if product_url:
            text_parts.append(f"Link: {product_url}")
        text_parts.append("Se curtir, te ajudo a fechar pedido por aqui 😉")
        caption = "\n".join(text_parts)

        can_send_media = (
            self.channel == Channel.WHATSAPP and bool(item.image_url) and hasattr(self.sender, "send_media")
        )
        if can_send_media:
            try:
                await self._send_media_and_log(
                    media_type="image",
                    media_url=str(item.image_url),
                    caption=caption,
                    flow_step=f"product_detail:{product_from}",
                )
                return
            except Exception:
                logger.warning(
                    "flow_catalog_media_failed_fallback_text",
                    extra={
                        "event": "flow_catalog_media_failed_fallback_text",
                        "company_id": self.company_id,
                        "conversation_id": str(self.conversation_id),
                        "contact_id": self.contact_id,
                        "catalog_item_id": str(item.id),
                    },
                )

        if item.image_url:
            caption += f"\nFoto: {item.image_url}"
        await self._send_and_log(text=caption)

    def _find_catalog_item(
        self,
        *,
        raw_product: str,
        show_only_active: bool,
        promotions_only: bool = False,
    ) -> CatalogItem | None:
        query = self._catalog_query(show_only_active=show_only_active)
        if raw_product:
            try:
                product_uuid = uuid.UUID(raw_product)
            except (TypeError, ValueError):
                product_uuid = None

            if product_uuid is not None:
                by_id = query.filter(CatalogItem.id == product_uuid).first()
                if by_id is not None and (not promotions_only or self._catalog_is_promotion_item(by_id)):
                    return by_id

            by_name = query.filter(CatalogItem.name == raw_product).first()
            if by_name is not None and (not promotions_only or self._catalog_is_promotion_item(by_name)):
                return by_name

        return None

    def _catalog_items_for_config(
        self,
        *,
        show_only_active: bool,
        promotions_only: bool,
    ) -> list[CatalogItem]:
        raw_items = self._catalog_query(show_only_active=show_only_active).order_by(CatalogItem.name.asc()).all()
        items = self._catalog_dedupe_items(raw_items)
        if not promotions_only:
            return items
        return [item for item in items if self._catalog_is_promotion_item(item)]

    def _catalog_query(self, *, show_only_active: bool = True):
        query = self.db.query(CatalogItem).filter(
            CatalogItem.company_id == self.company_id,
        )
        if show_only_active:
            query = query.filter(CatalogItem.is_active == True)  # noqa: E712
        return query

    async def _send_media_and_log(
        self,
        *,
        media_type: str,
        media_url: str,
        caption: str = "",
        flow_step: str | None = None,
    ) -> None:
        send_media = getattr(self.sender, "send_media", None)
        if send_media is None:
            text = caption.strip() if caption.strip() else media_url
            if caption.strip():
                text = f"{caption}\n{media_url}"
            await self._send_and_log(text=text)
            return

        result = await send_media(
            company_id=self.company_id,
            contact_id=self.contact_id,
            media_type=media_type,
            media_url=media_url,
            caption=caption,
        )
        if getattr(result, "status", "") == "fallback_text":
            logger.warning(
                "flow_catalog_media_fallback_text",
                extra={
                    "event": "flow_catalog_media_fallback_text",
                    "company_id": self.company_id,
                    "conversation_id": str(self.conversation_id),
                    "contact_id": self.contact_id,
                    "flow_step": flow_step or "",
                    "status_code": getattr(result, "status_code", None),
                },
            )
        self.message_repo.create(
            company_id=self.company_id,
            conversation_id=self.conversation_id,
            channel=self.channel,
            direction=MessageDirection.OUTBOUND,
            contact_id=self.contact_id,
            text=caption or media_url,
            payload={
                "origin": "flow_engine",
                "media_type": media_type,
                "media_url": media_url,
            },
            status=getattr(result, "status", "sent"),
        )

    @staticmethod
    def _catalog_view(config: dict) -> str:
        view = str(config.get("view") or "legacy").strip().lower()
        if view not in {"legacy", "categories", "products", "product_detail"}:
            return "legacy"
        return view

    @staticmethod
    def _catalog_page_size(raw_value: Any) -> int:
        try:
            value = int(raw_value)
        except (TypeError, ValueError):
            value = 8
        return max(3, min(value, 30))

    @staticmethod
    def _catalog_sort_key(value: str) -> str:
        normalized = unicodedata.normalize("NFKD", value or "")
        ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
        return ascii_only.lower().strip()

    @classmethod
    def _catalog_compact_title(cls, value: str, max_len: int = 24) -> str:
        text = " ".join((value or "").strip().split())
        if not text:
            return "Produto"
        if len(text) <= max_len:
            return text

        if " - " in text:
            head, tail = text.rsplit(" - ", 1)
            head = head.strip()
            tail = tail.strip()
            if tail:
                reserve = len(tail) + 3
                if reserve < max_len:
                    allowed = max_len - reserve
                    shortened = head[:allowed].rstrip()
                    if len(head) > allowed and allowed >= 2:
                        shortened = f"{shortened[:-1].rstrip()}…"
                    candidate = f"{shortened} - {tail}".strip()
                    if len(candidate) <= max_len:
                        return candidate

        head_size = max(8, max_len - 9)
        tail_size = max(4, max_len - head_size - 1)
        return f"{text[:head_size].rstrip()}…{text[-tail_size:].lstrip()}"

    @classmethod
    def _catalog_variant_hint(cls, item: CatalogItem) -> str:
        name = str(item.name or "").strip()
        if " - " in name:
            suffix = name.rsplit(" - ", 1)[-1].strip()
            if suffix:
                return suffix

        metadata = dict(item.metadata_json or {})
        product_url = str(metadata.get("product_url") or "").strip().rstrip("/")
        if product_url:
            slug = product_url.rsplit("/", 1)[-1]
            token = slug.rsplit("-", 1)[-1].strip()
            if token and token not in {"off", "sale"}:
                return token.replace("-", " ").title()
        return ""

    @classmethod
    def _catalog_product_option_titles(cls, items: list[CatalogItem]) -> dict[str, str]:
        titles: dict[str, str] = {}
        normalized_counts: dict[str, int] = {}
        entries: list[tuple[CatalogItem, str]] = []

        for item in items:
            base_title = cls._catalog_compact_title(str(item.name or ""), 24)
            entries.append((item, base_title))
            base_key = cls._catalog_sort_key(base_title)
            normalized_counts[base_key] = normalized_counts.get(base_key, 0) + 1

        used_keys: dict[str, int] = {}
        for item, base_title in entries:
            title = base_title
            base_key = cls._catalog_sort_key(base_title)
            if normalized_counts.get(base_key, 0) > 1:
                hint = cls._catalog_variant_hint(item)
                if hint:
                    full_name = str(item.name or "").strip()
                    if " - " in full_name:
                        full_name = full_name.rsplit(" - ", 1)[0].strip()
                    title = cls._catalog_compact_title(f"{full_name} - {hint}", 24)

            key = cls._catalog_sort_key(title)
            occurrence = used_keys.get(key, 0) + 1
            used_keys[key] = occurrence
            if occurrence > 1:
                marker = f" #{occurrence}"
                allowed = max(4, 24 - len(marker))
                title = f"{title[:allowed].rstrip()}{marker}"
                key = cls._catalog_sort_key(title)
                used_keys[key] = used_keys.get(key, 0) + 1

            titles[str(item.id)] = title
        return titles

    @classmethod
    def _catalog_product_option_description(cls, item: CatalogItem) -> str:
        price = f"R$ {item.price}" if item.price else "Ver detalhes"
        hint = cls._catalog_variant_hint(item)
        if hint:
            return f"{price} · {hint[:12]}"
        return price

    @classmethod
    def _catalog_item_dedupe_key(cls, item: CatalogItem) -> str:
        metadata = dict(item.metadata_json or {})
        external_ref = str(metadata.get("external_ref") or "").strip()
        if external_ref:
            return f"ref:{external_ref}"

        product_url = str(metadata.get("product_url") or "").strip().lower()
        if product_url:
            return f"url:{product_url}"

        return (
            f"name:{cls._catalog_sort_key(str(item.name or ''))}"
            f"|cat:{cls._catalog_sort_key(str(item.category or ''))}"
            f"|price:{cls._catalog_sort_key(str(item.price or ''))}"
        )

    @classmethod
    def _catalog_choose_better_item(cls, current: CatalogItem, incoming: CatalogItem) -> CatalogItem:
        current_has_image = bool(str(current.image_url or "").strip())
        incoming_has_image = bool(str(incoming.image_url or "").strip())
        if incoming_has_image and not current_has_image:
            return incoming
        if current_has_image and not incoming_has_image:
            return current

        current_updated = current.updated_at or current.created_at
        incoming_updated = incoming.updated_at or incoming.created_at
        if current_updated and incoming_updated:
            return incoming if incoming_updated >= current_updated else current
        return current

    @classmethod
    def _catalog_dedupe_items(cls, items: list[CatalogItem]) -> list[CatalogItem]:
        deduped: dict[str, CatalogItem] = {}
        for item in items:
            key = cls._catalog_item_dedupe_key(item)
            if key not in deduped:
                deduped[key] = item
                continue
            deduped[key] = cls._catalog_choose_better_item(deduped[key], item)
        return list(deduped.values())

    @classmethod
    def _is_catalog_restart_request(cls, text: str | None) -> bool:
        normalized = cls._catalog_sort_key(text or "")
        return normalized in CATALOG_RESTART_HINTS

    @classmethod
    def _catalog_macro_label(cls, raw_category: str | None) -> str:
        normalized = cls._catalog_sort_key(raw_category or "")
        if not normalized:
            return "Outros"
        if any(token in normalized for token in ("sale", "promocao", "off")):
            return "Promoção"
        if any(token in normalized for token in ("calcado", "sandalia", "tenis", "sapato", "chinelo")):
            return "Calçados"
        if any(token in normalized for token in ("acessorio", "bone")):
            return "Acessórios"
        if "calca" in normalized:
            return "Calças"
        if "regata" in normalized:
            return "Regatas"
        if "camiseta" in normalized:
            return "Camisetas"
        if "camisa" in normalized or "polo" in normalized:
            return "Camisas"
        if "short" in normalized:
            return "Shorts"
        return "Outros"

    @classmethod
    def _catalog_matches_category(cls, *, selected_category: str, item_category: str | None) -> bool:
        selected = (selected_category or "").strip()
        if not selected:
            return False
        macro_labels = {
            "Camisas",
            "Shorts",
            "Camisetas",
            "Regatas",
            "Calças",
            "Calçados",
            "Acessórios",
            "Promoção",
            "Outros",
        }
        item_macro = cls._catalog_macro_label(item_category)
        if selected in macro_labels:
            return item_macro == selected

        raw_item = (item_category or "").strip()
        if raw_item and cls._catalog_sort_key(raw_item) == cls._catalog_sort_key(selected):
            return True
        return item_macro == cls._catalog_macro_label(selected)

    @classmethod
    def _catalog_is_promotion_item(cls, item: CatalogItem) -> bool:
        category = cls._catalog_sort_key(str(item.category or ""))
        name = cls._catalog_sort_key(str(item.name or ""))
        metadata = dict(item.metadata_json or {})
        product_url = cls._catalog_sort_key(str(metadata.get("product_url") or ""))

        if "sale" in category:
            return True
        if re.search(r"(^|[^a-z0-9])off([^a-z0-9]|$)", name):
            return True
        return "/sale" in product_url or "-off" in product_url

    @staticmethod
    def _to_bool(raw_value: Any, default: bool) -> bool:
        if raw_value is None:
            return default
        if isinstance(raw_value, bool):
            return raw_value
        if isinstance(raw_value, str):
            value = raw_value.strip().lower()
            if value in {"false", "0", "off", "nao", "não"}:
                return False
            if value in {"true", "1", "on", "sim"}:
                return True
        return bool(raw_value)

    async def _send_coupon(self, config: dict, collected: dict) -> None:
        coupon_code = str(config.get("coupon_code") or "").strip().upper()
        coupon_type = str(config.get("coupon_type") or "").strip().lower()
        query = (
            self.db.query(Coupon)
            .filter(
                Coupon.company_id == self.company_id,
                Coupon.is_active == True,  # noqa: E712
            )
            .order_by(Coupon.created_at.desc())
        )
        if coupon_code:
            query = query.filter(Coupon.code == coupon_code)
        if coupon_type:
            query = query.filter(func.lower(Coupon.coupon_type) == coupon_type)

        coupon = None
        candidates = query.all()
        usage_by_coupon_id: dict[uuid.UUID, int] = {}
        if candidates:
            rows = (
                self.db.query(
                    CouponRedemption.coupon_id.label("coupon_id"),
                    func.count(CouponRedemption.id).label("usage_count"),
                )
                .filter(
                    CouponRedemption.company_id == self.company_id,
                    CouponRedemption.contact_id == self.contact_id,
                    CouponRedemption.coupon_id.in_([candidate.id for candidate in candidates]),
                )
                .group_by(CouponRedemption.coupon_id)
                .all()
            )
            usage_by_coupon_id = {
                row.coupon_id: int(getattr(row, "usage_count", 0) or 0)
                for row in rows
                if getattr(row, "coupon_id", None) is not None
            }

        for candidate in candidates:
            if self._is_coupon_available(candidate, usage_by_coupon_id.get(candidate.id, 0)):
                coupon = candidate
                break
        if not coupon:
            await self._send_and_log(text="No momento estamos sem cupom ativo, mas já já sai outro 😉")
            return

        coupon.current_uses += 1
        conversation = self.db.query(Conversation).filter(Conversation.id == self.conversation_id).first()
        redemption = CouponRedemption(
            company_id=self.company_id,
            coupon_id=coupon.id,
            contact_id=self.contact_id,
            contact_name=(conversation.contact_name if conversation else None),
            channel=self.channel,
            conversation_id=self.conversation_id,
            source_flow=f"flow:{collected.get('flow_id', '')}",
        )
        self.db.add(redemption)

        desc = coupon.description or "Desconto especial"
        if coupon.discount_percent:
            desc += f" – {coupon.discount_percent}% OFF"
        elif coupon.discount_value:
            desc += f" – R$ {coupon.discount_value} OFF"

        text = f"🎉 *Cupom para você!*\n\nCódigo: *{coupon.code}*\n{desc}"
        if coupon.valid_until:
            text += f"\nVálido até: {coupon.valid_until}"

        await self._send_and_log(text=text)

    @staticmethod
    def _parse_date_yyyy_mm_dd(value: str | None) -> date | None:
        if not value:
            return None
        raw = value.strip()
        if not raw:
            return None
        try:
            return datetime.strptime(raw, "%Y-%m-%d").date()
        except ValueError:
            return None

    def _is_coupon_available(self, coupon: Coupon, contact_uses: int = 0) -> bool:
        if coupon.max_uses and coupon.current_uses >= coupon.max_uses:
            return False
        if coupon.max_uses_per_contact and contact_uses >= coupon.max_uses_per_contact:
            return False
        valid_until = self._parse_date_yyyy_mm_dd(coupon.valid_until)
        if valid_until and valid_until < datetime.now(UTC).date():
            return False
        return True

    @staticmethod
    def _normalize_schedule_date(value: str | None) -> str:
        raw = (value or "").strip()
        if not raw:
            return ""
        if re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
            return raw
        match = re.match(r"^(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?$", raw)
        if match:
            day = int(match.group(1))
            month = int(match.group(2))
            year = int(match.group(3)) if match.group(3) else datetime.now(UTC).year
            if year < 100:
                year += 2000
            try:
                return date(year, month, day).isoformat()
            except ValueError:
                return raw
        return raw

    @staticmethod
    def _normalize_schedule_time(value: str | None) -> str:
        raw = (value or "").strip().lower().replace(" ", "")
        if not raw:
            return ""
        match = re.match(r"^([01]?\d|2[0-3])(?::?([0-5]\d))?h?$", raw)
        if match:
            hour = int(match.group(1))
            minute = int(match.group(2) or "0")
            return f"{hour:02d}:{minute:02d}"
        token = TIME_TOKEN_RE.search(raw)
        if token:
            clean = token.group(0).replace("h", "")
            if ":" not in clean:
                clean = f"{clean}:00"
            return FlowEngine._normalize_schedule_time(clean)
        return raw

    def _schedule_appointment(self, config: dict, collected: dict) -> None:
        name_var = str(config.get("name_var") or "name").strip()
        date_var = str(config.get("date_var") or "date").strip()
        time_var = str(config.get("time_var") or "time").strip()
        service_var = str(config.get("service_var") or "service").strip()
        notes_var = str(config.get("notes_var") or "notes").strip()

        raw_name = str(collected.get(name_var) or config.get("contact_name") or "").strip()
        raw_date = str(collected.get(date_var) or config.get("scheduled_date") or config.get("date") or "").strip()
        raw_time = str(collected.get(time_var) or config.get("scheduled_time") or config.get("time") or "").strip()
        raw_service = str(collected.get(service_var) or config.get("service") or "").strip()
        raw_notes = str(collected.get(notes_var) or config.get("notes") or "").strip()

        normalized_date = self._normalize_schedule_date(raw_date) or "a definir"
        normalized_time = self._normalize_schedule_time(raw_time) or "a definir"

        appointment = Appointment(
            company_id=self.company_id,
            contact_id=self.contact_id,
            contact_name=raw_name or None,
            channel=self.channel,
            scheduled_date=normalized_date,
            scheduled_time=normalized_time,
            service=raw_service or None,
            notes=raw_notes or None,
            conversation_id=self.conversation_id,
        )
        self.db.add(appointment)

        logger.info(
            "appointment_created_by_flow",
            extra={
                "event": "appointment_created_by_flow",
                "company_id": self.company_id,
                "contact_id": self.contact_id,
                "scheduled_date": normalized_date,
                "scheduled_time": normalized_time,
            },
        )
