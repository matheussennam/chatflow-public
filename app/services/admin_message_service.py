from __future__ import annotations

import logging
import uuid

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.domain.models import MessageDirection
from app.integrations.instagram_client import InstagramClient
from app.integrations.whatsapp_client import WhatsAppClient
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository

logger = logging.getLogger(__name__)


class AdminMessageService:
    def __init__(
        self,
        *,
        session: Session,
        whatsapp_client: WhatsAppClient,
        instagram_client: InstagramClient,
    ) -> None:
        self.session = session
        self.whatsapp_client = whatsapp_client
        self.instagram_client = instagram_client
        self.conversation_repository = ConversationRepository(session)
        self.message_repository = MessageRepository(session)

    async def send_manual_message(
        self,
        *,
        company_id: str,
        conversation_id: uuid.UUID,
        text: str,
    ) -> uuid.UUID:
        conversation = self.conversation_repository.get_by_id(
            company_id=company_id,
            conversation_id=conversation_id,
        )
        if conversation is None:
            raise NotFoundError(message="Conversation not found", code="conversation_not_found")

        outbound_message = self.message_repository.create(
            company_id=company_id,
            conversation_id=conversation.id,
            channel=conversation.channel,
            direction=MessageDirection.OUTBOUND,
            contact_id=conversation.external_contact_id,
            text=text,
            payload={"origin": "admin_manual"},
            status="queued",
        )

        try:
            if conversation.channel.value == "whatsapp":
                result = await self.whatsapp_client.send_text(
                    company_id=company_id,
                    contact_id=conversation.external_contact_id,
                    text=text,
                )
            else:
                result = await self.instagram_client.send_text(
                    company_id=company_id,
                    contact_id=conversation.external_contact_id,
                    text=text,
                )
            outbound_message.status = getattr(result, "status", "sent")
            outbound_message.external_message_id = getattr(result, "provider_message_id", None)

            self.session.commit()
            self.session.refresh(outbound_message)
            return outbound_message.id
        except Exception:
            self.session.rollback()
            logger.exception("manual_message_send_failed")
            raise
