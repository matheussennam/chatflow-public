from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select as sa_select

from app.api.dependencies import get_instagram_inbound_message_service
from app.core.config import get_settings
from app.core.errors import ForbiddenError, ValidationAppError
from app.core.logging import set_log_context
from app.core.security import verify_meta_signature
from app.domain.models import Channel, User
from app.services.inbound_message_service import InboundMessageCommand, InboundMessageResult, InboundMessageService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks/instagram", tags=["webhooks", "instagram"])


class InstagramWebhookEvent(BaseModel):
    company_id: str = Field(min_length=1, max_length=64)
    contact_id: str = Field(min_length=1, max_length=128)
    message_id: str | None = Field(default=None, max_length=128)
    text: str | None = Field(default=None)
    thread_id: str | None = Field(default=None, max_length=128)
    metadata: dict[str, Any] = Field(default_factory=dict)


class IgMessage(BaseModel):
    mid: str | None = None
    text: str | None = None


class IgMessaging(BaseModel):
    sender: dict[str, Any]
    recipient: dict[str, Any]
    message: IgMessage | None = None


class IgEntry(BaseModel):
    messaging: list[IgMessaging] = Field(default_factory=list)


class InstagramOfficialWebhook(BaseModel):
    entry: list[IgEntry]


class InstagramWebhookResponse(BaseModel):
    status: str
    action: str
    conversation_id: str
    inbound_message_id: str
    outbound_message_id: str | None = None
    template_key: str | None = None
    handoff: bool

    @classmethod
    def from_service_result(cls, result: InboundMessageResult) -> InstagramWebhookResponse:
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


def parse_instagram_payload(payload: dict[str, Any]) -> InstagramWebhookEvent:
    try:
        return InstagramWebhookEvent.model_validate(payload)
    except ValidationError:
        pass

    try:
        official = InstagramOfficialWebhook.model_validate(payload)
    except ValidationError as exc:
        raise ValidationAppError(
            message="Invalid Instagram webhook payload",
            code="invalid_instagram_payload",
            details={"errors": exc.errors()},
        ) from exc

    for entry in official.entry:
        for msg in entry.messaging:
            contact_id = str(msg.sender.get("id", ""))
            message_id = msg.message.mid if msg.message else None
            text = msg.message.text if msg.message else None
            if contact_id and text:
                return InstagramWebhookEvent(
                    company_id=get_settings().default_company_id,
                    contact_id=contact_id,
                    message_id=message_id,
                    text=text,
                    thread_id=None,
                    metadata={"source": "instagram_official"},
                )

    raise ValidationAppError(message="Instagram message text missing", code="missing_message_text")


def _verify_instagram_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> str:
    settings = get_settings()
    if hub_mode != "subscribe" or hub_verify_token != settings.instagram_verify_token:
        raise ForbiddenError(message="Invalid Instagram webhook verify token")
    return hub_challenge or ""


@router.get("", response_class=PlainTextResponse, summary="Instagram webhook verification")
def verify_instagram_webhook_root(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> str:
    return _verify_instagram_webhook(
        hub_mode=hub_mode,
        hub_verify_token=hub_verify_token,
        hub_challenge=hub_challenge,
    )


@router.get("/verify", response_class=PlainTextResponse, summary="Instagram webhook verification (legacy)")
def verify_instagram_webhook_legacy(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> str:
    return _verify_instagram_webhook(
        hub_mode=hub_mode,
        hub_verify_token=hub_verify_token,
        hub_challenge=hub_challenge,
    )


@router.post("", response_model=InstagramWebhookResponse, summary="Inbound Instagram webhook")
async def receive_instagram_webhook(
    request: Request,
    payload: dict[str, Any],
    service: InboundMessageService = Depends(get_instagram_inbound_message_service),
) -> InstagramWebhookResponse:
    settings = get_settings()
    if settings.meta_app_secret:
        body = await request.body()
        sig = request.headers.get("x-hub-signature-256", "")
        if not verify_meta_signature(body=body, signature_header=sig, app_secret=settings.meta_app_secret):
            raise ForbiddenError(message="Invalid webhook signature", code="invalid_signature")
    normalized = parse_instagram_payload(payload)
    db = service.session
    company_exists = db.scalar(sa_select(User.id).where(User.company_id == normalized.company_id).limit(1))
    if company_exists is None:
        logger.warning(
            "instagram_webhook_unknown_company",
            extra={
                "event": "instagram_webhook_unknown_company",
                "company_id": normalized.company_id,
                "channel": Channel.INSTAGRAM.value,
            },
        )
        raise ForbiddenError(message="Unknown company", code="unknown_company")
    set_log_context(
        company_id=normalized.company_id,
        contact_id=normalized.contact_id,
        message_id=normalized.message_id,
    )
    logger.info(
        "instagram_webhook_received",
        extra={
            "event": "instagram_webhook_received",
            "company_id": normalized.company_id,
            "contact_id": normalized.contact_id,
            "message_id": normalized.message_id,
            "channel": Channel.INSTAGRAM.value,
        },
    )
    result = await service.process(
        InboundMessageCommand(
            company_id=normalized.company_id,
            channel=Channel.INSTAGRAM,
            contact_id=normalized.contact_id,
            external_message_id=normalized.message_id,
            text=normalized.text,
            raw_payload=normalized.model_dump(mode="json"),
            external_thread_id=normalized.thread_id,
        )
    )
    return InstagramWebhookResponse.from_service_result(result)
