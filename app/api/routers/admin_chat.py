"""Chat simulator – test templates & flows without WhatsApp."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.dependencies import get_company_id_from_user, get_current_user, get_db
from app.domain.models import Channel
from app.integrations.whatsapp_client import SendResult
from app.services.handoff_service import HandoffService
from app.services.inbound_message_service import InboundMessageCommand, InboundMessageService
from app.services.template_router_service import TemplateRouterService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin/chat",
    tags=["admin", "chat"],
    dependencies=[Depends(get_current_user)],
)


# ── Response collector (mock sender) ─────────────────────────────


class ResponseCollector:
    """Captures all messages the bot would send instead of calling WhatsApp."""

    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []

    async def send_text(
        self,
        *,
        company_id: str,
        contact_id: str,
        text: str,
        reply_to_message_id: str | None = None,
    ) -> SendResult:
        self.messages.append({"type": "text", "text": text})
        return SendResult(provider_message_id=f"sim-{uuid.uuid4()}", status="simulated")

    async def send_buttons(
        self,
        *,
        company_id: str,
        contact_id: str,
        body_text: str,
        buttons: list[dict[str, str]],
        header: str | None = None,
        footer: str | None = None,
    ) -> SendResult:
        self.messages.append(
            {
                "type": "buttons",
                "text": body_text,
                "buttons": buttons,
                "header": header,
                "footer": footer,
            }
        )
        return SendResult(provider_message_id=f"sim-{uuid.uuid4()}", status="simulated")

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
    ) -> SendResult:
        self.messages.append(
            {
                "type": "list",
                "text": body_text,
                "button_text": button_text,
                "sections": sections,
                "header": header,
                "footer": footer,
            }
        )
        return SendResult(provider_message_id=f"sim-{uuid.uuid4()}", status="simulated")

    async def send_media(
        self,
        *,
        company_id: str,
        contact_id: str,
        media_type: str,
        media_url: str,
        caption: str = "",
    ) -> SendResult:
        self.messages.append(
            {
                "type": "media",
                "media_type": media_type,
                "media_url": media_url,
                "text": caption,
            }
        )
        return SendResult(provider_message_id=f"sim-{uuid.uuid4()}", status="simulated")


# ── Schemas ──────────────────────────────────────────────────────


class ChatTestRequest(BaseModel):
    text: str


class ChatReply(BaseModel):
    type: str
    text: str
    buttons: list[dict[str, str]] | None = None
    header: str | None = None
    footer: str | None = None
    button_text: str | None = None
    sections: list[dict] | None = None
    media_type: str | None = None
    media_url: str | None = None


class ChatTestResponse(BaseModel):
    action: str
    replies: list[ChatReply]
    template_key: str | None = None
    conversation_id: str | None = None
    handoff: bool = False


# ── Endpoint ─────────────────────────────────────────────────────


@router.post("/test", response_model=ChatTestResponse)
async def test_chat(
    body: ChatTestRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> ChatTestResponse:
    """Process a message through the bot pipeline and return responses."""
    collector = ResponseCollector()

    service = InboundMessageService(
        session=db,
        template_router_service=TemplateRouterService(db),
        handoff_service=HandoffService(db),
        sender_client=collector,
    )

    result = await service.process(
        InboundMessageCommand(
            company_id=company_id,
            channel=Channel.WHATSAPP,
            contact_id="chat-simulator",
            external_message_id=f"sim-{uuid.uuid4()}",
            text=body.text,
            raw_payload={"source": "chat_simulator"},
        )
    )

    replies = [ChatReply(**msg) for msg in collector.messages]

    return ChatTestResponse(
        action=result.action,
        replies=replies,
        template_key=result.template_key,
        conversation_id=str(result.conversation_id) if result.conversation_id else None,
        handoff=result.handoff,
    )


@router.post("/reset")
async def reset_chat(
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Reset chat simulator session (clear flow state)."""
    from app.repositories.session_repository import SessionRepository

    session_repo = SessionRepository(db)

    # Find active session for the simulator contact
    from app.repositories.conversation_repository import ConversationRepository

    conv_repo = ConversationRepository(db)
    conversation = conv_repo.get_by_contact(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id="chat-simulator",
    )

    if conversation:
        active_session = session_repo.get_active_for_conversation(
            company_id=company_id,
            conversation_id=conversation.id,
        )
        if active_session:
            active_session.state = {}
            active_session.is_active = False
            db.commit()

    return {"status": "reset"}
