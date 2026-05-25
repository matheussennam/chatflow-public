from __future__ import annotations

from app.domain.models import Channel, Conversation
from app.domain.models import Session as ConversationSession
from app.repositories.session_repository import SessionRepository


def test_get_active_for_conversation_prefers_session_with_flow_and_deactivates_duplicates(db_session):
    company_id = "acme"
    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id="5511999999999",
    )
    db_session.add(conversation)
    db_session.flush()

    without_flow = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={"started_by": "inbound"},
        is_active=True,
    )
    with_flow = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={"flow_id": "flow-123", "current_step": 1, "waiting_for": "user_reply"},
        is_active=True,
    )
    db_session.add_all([without_flow, with_flow])
    db_session.flush()

    repo = SessionRepository(db_session)
    active = repo.get_active_for_conversation(
        company_id=company_id,
        conversation_id=conversation.id,
    )
    db_session.flush()

    assert active is not None
    assert active.id == with_flow.id

    db_session.refresh(without_flow)
    db_session.refresh(with_flow)
    assert with_flow.is_active is True
    assert without_flow.is_active is False
