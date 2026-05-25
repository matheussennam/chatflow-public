from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

_request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)
_company_id_ctx: ContextVar[str | None] = ContextVar("company_id", default=None)
_contact_id_ctx: ContextVar[str | None] = ContextVar("contact_id", default=None)
_message_id_ctx: ContextVar[str | None] = ContextVar("message_id", default=None)


def set_log_context(
    *,
    request_id: str | None = None,
    company_id: str | None = None,
    contact_id: str | None = None,
    message_id: str | None = None,
) -> None:
    if request_id is not None:
        _request_id_ctx.set(str(request_id))
    if company_id is not None:
        _company_id_ctx.set(str(company_id))
    if contact_id is not None:
        _contact_id_ctx.set(str(contact_id))
    if message_id is not None:
        _message_id_ctx.set(str(message_id))


def clear_log_context() -> None:
    _request_id_ctx.set(None)
    _company_id_ctx.set(None)
    _contact_id_ctx.set(None)
    _message_id_ctx.set(None)


def get_log_context() -> dict[str, str | None]:
    return {
        "request_id": _request_id_ctx.get(),
        "company_id": _company_id_ctx.get(),
        "contact_id": _contact_id_ctx.get(),
        "message_id": _message_id_ctx.get(),
    }


def mask_contact_id(contact_id: str | None) -> str | None:
    if not contact_id:
        return None
    value = str(contact_id)
    if len(value) <= 4:
        return "*" * len(value)
    return f"{value[:2]}***{value[-2:]}"


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        context = get_log_context()

        request_id = getattr(record, "request_id", None) or context.get("request_id")
        company_id = getattr(record, "company_id", None) or context.get("company_id")
        contact_id = getattr(record, "contact_id", None) or context.get("contact_id")
        message_id = getattr(record, "message_id", None) or context.get("message_id")

        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id,
            "company_id": company_id,
            "contact_id": mask_contact_id(contact_id),
            "message_id": message_id,
        }

        for key in (
            "event",
            "path",
            "method",
            "status_code",
            "duration_ms",
            "channel",
            "template_key",
            "external_message_id",
            "conversation_id",
        ):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps({k: v for k, v in payload.items() if v is not None}, ensure_ascii=True)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(level.upper())
    root_logger.addHandler(handler)

    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(logger_name)
        logger.handlers.clear()
        logger.propagate = True
