from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.domain.models import Channel, Conversation, ConversationStatus


class ConversationRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, *, company_id: str, conversation_id: uuid.UUID) -> Conversation | None:
        stmt = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.company_id == company_id,
        )
        return self.session.scalar(stmt)

    def get_by_contact(
        self,
        *,
        company_id: str,
        channel: Channel,
        external_contact_id: str,
    ) -> Conversation | None:
        stmt = select(Conversation).where(
            Conversation.company_id == company_id,
            Conversation.channel == channel,
            Conversation.external_contact_id == external_contact_id,
        )
        return self.session.scalar(stmt)

    def create(
        self,
        *,
        company_id: str,
        channel: Channel,
        external_contact_id: str,
        external_thread_id: str | None = None,
    ) -> Conversation:
        conversation = Conversation(
            company_id=company_id,
            channel=channel,
            external_contact_id=external_contact_id,
            external_thread_id=external_thread_id,
            status=ConversationStatus.OPEN,
            last_message_at=datetime.now(UTC),
        )
        self.session.add(conversation)
        self.session.flush()
        return conversation

    def touch_last_message(self, conversation: Conversation) -> None:
        conversation.last_message_at = datetime.now(UTC)
        self.session.add(conversation)

    def set_status(
        self,
        conversation: Conversation,
        *,
        status: ConversationStatus,
        handoff_reason: str | None = None,
    ) -> Conversation:
        conversation.status = status
        conversation.handoff_reason = handoff_reason
        self.session.add(conversation)
        return conversation

    def delete(self, conversation: Conversation) -> None:
        from app.domain.models import Message, Session

        self.session.query(Message).filter(Message.conversation_id == conversation.id).delete()
        self.session.query(Session).filter(Session.conversation_id == conversation.id).delete()
        self.session.delete(conversation)

    def list_recent(
        self,
        *,
        company_id: str,
        limit: int = 50,
        status: ConversationStatus | None = None,
        channel: Channel | None = None,
    ) -> list[Conversation]:
        stmt: Select[tuple[Conversation]] = select(Conversation).where(Conversation.company_id == company_id)
        if status is not None:
            stmt = stmt.where(Conversation.status == status)
        if channel is not None:
            stmt = stmt.where(Conversation.channel == channel)
        # Stable ordering: newest conversation activity first.
        # Tie-break by row id so UI order does not "shuffle" when timestamps match.
        stmt = stmt.order_by(
            Conversation.last_message_at.desc().nullslast(),
            Conversation.updated_at.desc(),
            Conversation.created_at.desc(),
            Conversation.id.desc(),
        ).limit(limit)
        return list(self.session.scalars(stmt).all())
