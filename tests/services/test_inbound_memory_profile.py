from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.models import (
    AutomationFlow,
    Channel,
    Conversation,
    FlowStatus,
    Message,
    MessageDirection,
)
from app.integrations.whatsapp_client import SendResult
from app.services.handoff_service import HandoffService
from app.services.inbound_message_service import InboundMessageCommand, InboundMessageService
from app.services.template_router_service import TemplateRouterService


class FakeSender:
    async def send_text(self, *, company_id: str, contact_id: str, text: str, reply_to_message_id=None):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")

    async def send_buttons(self, **kwargs):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")

    async def send_list(self, **kwargs):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")


def _build_service(db_session) -> InboundMessageService:
    return InboundMessageService(
        session=db_session,
        template_router_service=TemplateRouterService(db_session),
        handoff_service=HandoffService(db_session),
        sender_client=FakeSender(),
    )


def _inbound(
    *,
    service: InboundMessageService,
    company_id: str,
    contact_id: str,
    text: str,
    external_message_id: str,
):
    return service.process(
        InboundMessageCommand(
            company_id=company_id,
            channel=Channel.WHATSAPP,
            contact_id=contact_id,
            external_message_id=external_message_id,
            text=text,
            raw_payload={"source": "test"},
        )
    )


def _create_name_flow(db_session, *, company_id: str, ask_always: bool = False) -> None:
    flow = AutomationFlow(
        company_id=company_id,
        name="Fluxo Nome",
        description="Pergunta nome e confirma",
        trigger_keywords=["oi"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "ask_question",
                "config": {
                    "text": "Antes de te passar os detalhes, qual é o seu nome?",
                    "variable": "name",
                    "ask_always": ask_always,
                },
                "next_step": 1,
            },
            {
                "type": "send_message",
                "config": {"text": "Prazer, {{name}}! 😊"},
                "next_step": 2,
            },
            {
                "type": "handoff",
                "config": {"text": "Atendente em seguida."},
            },
        ],
    )
    db_session.add(flow)
    db_session.commit()


@pytest.mark.asyncio
async def test_memory_autofill_skips_name_question_on_second_run(db_session):
    company_id = "acme"
    contact_id = "5511999999999"
    _create_name_flow(db_session, company_id=company_id)

    service = _build_service(db_session)

    first = await _inbound(
        service=service,
        company_id=company_id,
        contact_id=contact_id,
        text="oi",
        external_message_id="m1",
    )
    assert first.action == "flow_started"

    second = await _inbound(
        service=service,
        company_id=company_id,
        contact_id=contact_id,
        text="Sergio",
        external_message_id="m2",
    )
    assert second.action == "handoff"
    assert second.handoff is True

    third = await _inbound(
        service=service,
        company_id=company_id,
        contact_id=contact_id,
        text="oi",
        external_message_id="m3",
    )
    assert third.action == "flow_started"

    conversation = (
        db_session.query(Conversation)
        .filter(
            Conversation.company_id == company_id,
            Conversation.channel == Channel.WHATSAPP,
            Conversation.external_contact_id == contact_id,
        )
        .first()
    )
    assert conversation is not None
    assert conversation.contact_profile.get("name") == "Sergio"
    assert conversation.contact_profile.get("memory_expires_at")

    question_messages = (
        db_session.query(Message)
        .filter(
            Message.company_id == company_id,
            Message.conversation_id == conversation.id,
            Message.direction == MessageDirection.OUTBOUND,
            Message.text.like("%qual é o seu nome%"),
        )
        .all()
    )
    assert len(question_messages) == 1


@pytest.mark.asyncio
async def test_memory_expired_asks_name_again(db_session):
    company_id = "acme"
    contact_id = "5511888888888"
    _create_name_flow(db_session, company_id=company_id)
    service = _build_service(db_session)

    await _inbound(
        service=service,
        company_id=company_id,
        contact_id=contact_id,
        text="oi",
        external_message_id="x1",
    )
    await _inbound(
        service=service,
        company_id=company_id,
        contact_id=contact_id,
        text="Ana",
        external_message_id="x2",
    )

    conversation = (
        db_session.query(Conversation)
        .filter(
            Conversation.company_id == company_id,
            Conversation.channel == Channel.WHATSAPP,
            Conversation.external_contact_id == contact_id,
        )
        .first()
    )
    assert conversation is not None
    expired_profile = dict(conversation.contact_profile or {})
    expired_profile["memory_expires_at"] = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    conversation.contact_profile = expired_profile
    db_session.add(conversation)
    db_session.commit()

    await _inbound(
        service=service,
        company_id=company_id,
        contact_id=contact_id,
        text="oi",
        external_message_id="x3",
    )

    question_messages = (
        db_session.query(Message)
        .filter(
            Message.company_id == company_id,
            Message.conversation_id == conversation.id,
            Message.direction == MessageDirection.OUTBOUND,
            Message.text.like("%qual é o seu nome%"),
        )
        .all()
    )
    assert len(question_messages) == 2


@pytest.mark.asyncio
async def test_ask_always_forces_question_even_with_memory(db_session):
    company_id = "acme"
    contact_id = "5511777777777"
    _create_name_flow(db_session, company_id=company_id, ask_always=True)

    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id=contact_id,
        contact_profile={
            "name": "Matheus",
            "memory_updated_at": datetime.now(UTC).isoformat(),
            "memory_expires_at": (datetime.now(UTC) + timedelta(days=90)).isoformat(),
        },
    )
    db_session.add(conversation)
    db_session.commit()

    service = _build_service(db_session)
    result = await _inbound(
        service=service,
        company_id=company_id,
        contact_id=contact_id,
        text="oi",
        external_message_id="z1",
    )
    assert result.action == "flow_started"

    question_messages = (
        db_session.query(Message)
        .filter(
            Message.company_id == company_id,
            Message.conversation_id == conversation.id,
            Message.direction == MessageDirection.OUTBOUND,
            Message.text.like("%qual é o seu nome%"),
        )
        .all()
    )
    assert len(question_messages) == 1
