from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.domain.models import Conversation, ConversationStatus, MessageDirection
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository
from app.repositories.session_repository import SessionRepository


class HandoffService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.conversation_repository = ConversationRepository(session)
        self.message_repository = MessageRepository(session)
        self.session_repository = SessionRepository(session)

    def handoff_to_human(
        self,
        *,
        company_id: str,
        conversation_id: uuid.UUID,
        reason: str,
        triggered_by: str = "system",
    ) -> Conversation:
        conversation = self.conversation_repository.get_by_id(
            company_id=company_id,
            conversation_id=conversation_id,
        )
        if conversation is None:
            raise NotFoundError(message="Conversation not found", code="conversation_not_found")

        self.apply_handoff(conversation=conversation, reason=reason, triggered_by=triggered_by, commit=False)
        self.session.commit()
        self.session.refresh(conversation)
        return conversation

    def apply_handoff(
        self,
        *,
        conversation: Conversation,
        reason: str,
        triggered_by: str = "system",
        commit: bool = False,
    ) -> Conversation:
        self.conversation_repository.set_status(
            conversation,
            status=ConversationStatus.HANDOFF,
            handoff_reason=reason,
        )

        active_session = self.session_repository.get_active_for_conversation(
            company_id=conversation.company_id,
            conversation_id=conversation.id,
        )
        if active_session is not None:
            merged_state = dict(active_session.state or {})
            merged_state.update(
                {
                    "handoff": True,
                    "handoff_reason": reason,
                    "handoff_at": datetime.now(UTC).isoformat(),
                }
            )
            self.session_repository.update_state(active_session, merged_state)
            self.session_repository.deactivate(active_session)

        self.message_repository.create(
            company_id=conversation.company_id,
            conversation_id=conversation.id,
            channel=conversation.channel,
            direction=MessageDirection.SYSTEM,
            contact_id=conversation.external_contact_id,
            text=f"Handoff para humano acionado ({triggered_by})",
            payload={"reason": reason, "triggered_by": triggered_by},
            status="logged",
        )

        if commit:
            self.session.commit()
        return conversation

    def resume_automation(
        self,
        *,
        company_id: str,
        conversation_id: uuid.UUID,
        reason: str = "manual_resume",
    ) -> Conversation:
        conversation = self.conversation_repository.get_by_id(
            company_id=company_id,
            conversation_id=conversation_id,
        )
        if conversation is None:
            raise NotFoundError(message="Conversation not found", code="conversation_not_found")

        self.conversation_repository.set_status(
            conversation,
            status=ConversationStatus.OPEN,
            handoff_reason=None,
        )

        current_active = self.session_repository.get_active_for_conversation(
            company_id=company_id,
            conversation_id=conversation.id,
        )
        if current_active is None:
            self.session_repository.create(
                company_id=company_id,
                conversation_id=conversation.id,
                channel=conversation.channel,
                state={"resumed_reason": reason},
                is_active=True,
            )

        self.message_repository.create(
            company_id=company_id,
            conversation_id=conversation.id,
            channel=conversation.channel,
            direction=MessageDirection.SYSTEM,
            contact_id=conversation.external_contact_id,
            text="Automacao retomada por operador",
            payload={"reason": reason},
            status="logged",
        )
        self.session.commit()
        self.session.refresh(conversation)
        return conversation
