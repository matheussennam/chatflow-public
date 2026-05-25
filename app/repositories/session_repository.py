from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.domain.models import Channel
from app.domain.models import Session as ConversationSession


class SessionRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_active_for_conversation(
        self,
        *,
        company_id: str,
        conversation_id: uuid.UUID,
    ) -> ConversationSession | None:
        stmt = (
            select(ConversationSession)
            .where(
                ConversationSession.company_id == company_id,
                ConversationSession.conversation_id == conversation_id,
                ConversationSession.is_active.is_(True),
            )
            .with_for_update(skip_locked=False)
            .order_by(
                ConversationSession.updated_at.desc(),
                ConversationSession.created_at.desc(),
                ConversationSession.id.desc(),
            )
        )
        sessions = list(self.session.scalars(stmt).all())
        if not sessions:
            return None

        chosen = sessions[0]
        for candidate in sessions:
            state = dict(candidate.state or {})
            if state.get("flow_id"):
                chosen = candidate
                break

        if len(sessions) > 1:
            now = datetime.now(UTC)
            for stale in sessions:
                if stale.id == chosen.id:
                    continue
                stale.is_active = False
                stale.ended_at = stale.ended_at or now
                self.session.add(stale)

        return chosen

    def create(
        self,
        *,
        company_id: str,
        conversation_id: uuid.UUID,
        channel: Channel,
        state: dict[str, Any] | None = None,
        is_active: bool = True,
    ) -> ConversationSession:
        session = ConversationSession(
            company_id=company_id,
            conversation_id=conversation_id,
            channel=channel,
            state=state or {},
            is_active=is_active,
        )
        self.session.add(session)
        self.session.flush()
        return session

    def update_state(self, session_obj: ConversationSession, state: dict[str, Any]) -> ConversationSession:
        session_obj.state = state
        flag_modified(session_obj, "state")
        self.session.add(session_obj)
        return session_obj

    def deactivate(self, session_obj: ConversationSession) -> ConversationSession:
        session_obj.is_active = False
        session_obj.ended_at = datetime.now(UTC)
        self.session.add(session_obj)
        return session_obj
