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
async def test_flow_engine_blocks_non_date_input_for_date_question(db_session):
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
        name="Fluxo Data",
        description="Valida data",
        trigger_keywords=["data"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "ask_question",
                "config": {
                    "text": "Se curtir algo, quando você pensa em vir à loja?",
                    "variable": "visit_day_time",
                },
                "next_step": 1,
            },
            {
                "type": "send_message",
                "config": {"text": "Perfeito! Te aguardo em {{visit_day_time}} 😉"},
                "next_step": 2,
            },
            {
                "type": "handoff",
                "config": {"text": "Claro! Vou te conectar com um atendente agora 😊"},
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

    handled_invalid = await engine.handle_inbound(
        session=session,
        inbound_text="pode me mandar o catalogo?",
        raw_payload={},
    )
    assert handled_invalid is True
    db_session.refresh(session)
    assert session.state.get("current_step") == 0
    assert session.state.get("waiting_for") == "user_reply"

    invalid_reply = (
        db_session.query(Message)
        .filter(
            Message.company_id == company_id,
            Message.conversation_id == conversation.id,
            Message.direction == MessageDirection.OUTBOUND,
            Message.text.like("%Me diz só um dia/data ou horário%"),
        )
        .first()
    )
    assert invalid_reply is not None

    handled_valid = await engine.handle_inbound(
        session=session,
        inbound_text="amanhã 16h",
        raw_payload={},
    )
    assert handled_valid is True
    db_session.refresh(session)

    confirmation = (
        db_session.query(Message)
        .filter(
            Message.company_id == company_id,
            Message.conversation_id == conversation.id,
            Message.direction == MessageDirection.OUTBOUND,
            Message.text.like("%Te aguardo em%"),
        )
        .order_by(Message.created_at.desc())
        .first()
    )
    assert confirmation is not None
    assert "amanhã 16h" in (confirmation.text or "")


@pytest.mark.asyncio
async def test_flow_engine_accepts_uppercase_step_types_from_import(db_session):
    company_id = "acme"
    contact_id = "5511888888888"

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
        name="Fluxo Uppercase",
        description="Compatibilidade com tipos em maiúsculo",
        trigger_keywords=["upper"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "SEND_MESSAGE",
                "config": {"text": "Fluxo iniciado com tipos em maiúsculo"},
            },
            {
                "type": "SEND_BUTTONS",
                "config": {
                    "text": "Escolha uma opção",
                    "buttons": [{"id": "to_handoff", "title": "Atendente"}],
                },
                "on_response": {"to_handoff": 2},
            },
            {
                "type": "HANDOFF",
                "config": {"text": "Conectando atendente..."},
            },
        ],
    )
    db_session.add(flow)
    db_session.commit()

    class CollectingSender(FakeSender):
        def __init__(self) -> None:
            self.texts: list[str] = []
            self.buttons_sent = 0

        async def send_text(self, *, company_id: str, contact_id: str, text: str, reply_to_message_id=None):
            self.texts.append(text)
            return await super().send_text(
                company_id=company_id,
                contact_id=contact_id,
                text=text,
                reply_to_message_id=reply_to_message_id,
            )

        async def send_buttons(self, **kwargs):
            self.buttons_sent += 1
            return await super().send_buttons(**kwargs)

    sender = CollectingSender()

    engine = FlowEngine(
        db=db_session,
        sender=sender,
        company_id=company_id,
        channel=Channel.WHATSAPP,
        contact_id=contact_id,
        conversation_id=conversation.id,
    )

    started = await engine.start_flow(session=session, flow_id=flow.id)
    assert started is True

    assert any("Fluxo iniciado com tipos em maiúsculo" in text for text in sender.texts)
    assert sender.buttons_sent == 1

    first_outbound = (
        db_session.query(Message)
        .filter(
            Message.company_id == company_id,
            Message.conversation_id == conversation.id,
            Message.direction == MessageDirection.OUTBOUND,
            Message.text.like("%Fluxo iniciado com tipos em maiúsculo%"),
        )
        .first()
    )
    assert first_outbound is not None
