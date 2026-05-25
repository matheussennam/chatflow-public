from __future__ import annotations

import uuid

import pytest

from app.domain.models import (
    AutomationFlow,
    Channel,
    Conversation,
    FlowStatus,
    Message,
    MessageDirection,
)
from app.domain.models import (
    Session as ConversationSession,
)
from app.integrations.whatsapp_client import SendResult
from app.services.flow_engine import FlowEngine


class FakeSender:
    async def send_text(self, *, company_id: str, contact_id: str, text: str, reply_to_message_id=None):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")

    async def send_buttons(self, **kwargs):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")

    async def send_list(self, **kwargs):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")


@pytest.mark.asyncio
async def test_terminal_send_message_stops_flow_without_fallback(db_session):
    company_id = "acme"
    contact_id = "5511999999999"

    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id=contact_id,
    )
    db_session.add(conversation)
    db_session.flush()

    session = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={},
    )
    db_session.add(session)

    flow = AutomationFlow(
        company_id=company_id,
        name="Fluxo Terminal",
        description="Valida terminal true",
        trigger_keywords=["terminal"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "send_buttons",
                "config": {
                    "text": "Escolha uma opção",
                    "buttons": [
                        {"id": "finish", "title": "Encerrar"},
                    ],
                },
                "on_response": {"finish": 1},
            },
            {
                "type": "send_message",
                "config": {"text": "Perfeito! Encerrando 😊", "terminal": True},
            },
            {
                "type": "send_message",
                "config": {"text": "Não tenho certeza se entendi 😅"},
                "next_step": 0,
            },
        ],
    )
    db_session.add(flow)
    db_session.commit()

    engine = FlowEngine(
        db=db_session,
        sender=FakeSender(),
        company_id=company_id,
        channel=Channel.WHATSAPP,
        contact_id=contact_id,
        conversation_id=conversation.id,
    )

    started = await engine.start_flow(session=session, flow_id=flow.id)
    assert started is True

    handled = await engine.handle_inbound(
        session=session,
        inbound_text="encerrar",
        raw_payload={},
    )
    assert handled is True
    db_session.refresh(session)
    assert "flow_id" not in (session.state or {})

    sent_texts = [
        msg.text or ""
        for msg in db_session.query(Message)
        .filter(
            Message.company_id == company_id,
            Message.conversation_id == conversation.id,
            Message.direction == MessageDirection.OUTBOUND,
        )
        .all()
    ]
    assert any("Perfeito! Encerrando" in text for text in sent_texts)
    assert not any("Não tenho certeza se entendi" in text for text in sent_texts)


@pytest.mark.asyncio
async def test_goodbye_copy_in_branch_also_ends_flow_without_fallback(db_session):
    company_id = "acme"
    contact_id = "5511999999999"

    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id=contact_id,
    )
    db_session.add(conversation)
    db_session.flush()

    session = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={},
    )
    db_session.add(session)

    flow = AutomationFlow(
        company_id=company_id,
        name="Fluxo Goodbye Branch",
        description="Valida heurística de encerramento por copy",
        trigger_keywords=["goodbye"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "send_buttons",
                "config": {
                    "text": "Posso ajudar com mais algo?",
                    "buttons": [{"id": "finish", "title": "Encerrar"}],
                },
                "on_response": {"finish": 1},
            },
            {
                "type": "send_message",
                "config": {"text": "Perfeito! Quando quiser, e so me chamar por aqui 😊"},
            },
            {
                "type": "send_message",
                "config": {"text": "Não tenho certeza se entendi 😅"},
                "next_step": 0,
            },
        ],
    )
    db_session.add(flow)
    db_session.commit()

    engine = FlowEngine(
        db=db_session,
        sender=FakeSender(),
        company_id=company_id,
        channel=Channel.WHATSAPP,
        contact_id=contact_id,
        conversation_id=conversation.id,
    )

    started = await engine.start_flow(session=session, flow_id=flow.id)
    assert started is True

    handled = await engine.handle_inbound(
        session=session,
        inbound_text="encerrar",
        raw_payload={},
    )
    assert handled is True
    db_session.refresh(session)
    assert "flow_id" not in (session.state or {})

    sent_texts = [
        msg.text or ""
        for msg in db_session.query(Message)
        .filter(
            Message.company_id == company_id,
            Message.conversation_id == conversation.id,
            Message.direction == MessageDirection.OUTBOUND,
        )
        .all()
    ]
    assert any("Quando quiser" in text for text in sent_texts)
    assert not any("Não tenho certeza se entendi" in text for text in sent_texts)
