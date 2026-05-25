from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.domain.models import Channel, Message, MessageDirection


class MessageRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        *,
        company_id: str,
        conversation_id: uuid.UUID,
        channel: Channel,
        direction: MessageDirection,
        contact_id: str,
        text: str | None,
        payload: dict[str, Any],
        status: str,
        external_message_id: str | None = None,
        template_key: str | None = None,
    ) -> Message:
        message = Message(
            company_id=company_id,
            conversation_id=conversation_id,
            channel=channel,
            direction=direction,
            contact_id=contact_id,
            external_message_id=external_message_id,
            text=text,
            payload=payload,
            template_key=template_key,
            status=status,
        )
        self.session.add(message)
        self.session.flush()
        return message

    def list_by_conversation(
        self,
        *,
        company_id: str,
        conversation_id: uuid.UUID,
        limit: int = 100,
    ) -> list[Message]:
        stmt: Select[tuple[Message]] = (
            select(Message)
            .where(
                Message.company_id == company_id,
                Message.conversation_id == conversation_id,
            )
            .order_by(Message.created_at.asc(), Message.id.asc())
            .limit(limit)
        )
        return list(self.session.scalars(stmt).all())

    def get_by_external_message_id(
        self,
        *,
        company_id: str,
        channel: Channel,
        external_message_id: str,
    ) -> Message | None:
        stmt = select(Message).where(
            Message.company_id == company_id,
            Message.channel == channel,
            Message.external_message_id == external_message_id,
        )
        return self.session.scalar(stmt)

    def get_last_message_for_conversation(
        self,
        *,
        company_id: str,
        conversation_id: uuid.UUID,
    ) -> Message | None:
        stmt: Select[tuple[Message]] = (
            select(Message)
            .where(
                Message.company_id == company_id,
                Message.conversation_id == conversation_id,
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(1)
        )
        return self.session.scalar(stmt)
