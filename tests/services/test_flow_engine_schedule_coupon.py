from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.models import (
    Appointment,
    AutomationFlow,
    Channel,
    Conversation,
    Coupon,
    CouponRedemption,
    FlowStatus,
    Message,
    MessageDirection,
)
from app.domain.models import Session as ConversationSession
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
async def test_schedule_step_creates_appointment(db_session):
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
        name="Fluxo Agendamento Runtime",
        description="Cria appointment direto",
        trigger_keywords=["agendar"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "schedule",
                "config": {
                    "contact_name": "Sergio",
                    "scheduled_date": "10/03/2026",
                    "scheduled_time": "16h",
                    "service": "Visita loja",
                    "notes": "cliente quer provar tamanhos",
                },
                "next_step": 1,
            },
            {
                "type": "handoff",
                "config": {"text": "Conectando atendente..."},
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

    appointment = (
        db_session.query(Appointment)
        .filter(
            Appointment.company_id == company_id,
            Appointment.contact_id == contact_id,
        )
        .first()
    )
    assert appointment is not None
    assert appointment.scheduled_date == "2026-03-10"
    assert appointment.scheduled_time == "16:00"
    assert appointment.contact_name == "Sergio"
    assert appointment.service == "Visita loja"


@pytest.mark.asyncio
async def test_send_coupon_without_code_uses_latest_valid_coupon(db_session):
    company_id = "acme"
    contact_id = "5511888888888"
    now = datetime.now(UTC)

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

    older_valid = Coupon(
        company_id=company_id,
        code="PROMO10",
        description="Cupom válido",
        discount_percent=10,
        is_active=True,
        valid_until="2099-12-31",
    )
    older_valid.created_at = now - timedelta(days=2)

    newer_expired = Coupon(
        company_id=company_id,
        code="PROMO30",
        description="Cupom expirado",
        discount_percent=30,
        is_active=True,
        valid_until="2020-01-01",
    )
    newer_expired.created_at = now - timedelta(days=1)

    db_session.add_all([older_valid, newer_expired])

    flow = AutomationFlow(
        company_id=company_id,
        name="Fluxo Cupom Auto",
        description="Sem coupon_code fixo",
        trigger_keywords=["cupom"],
        status=FlowStatus.ACTIVE,
        steps=[
            {"type": "send_coupon", "config": {}, "next_step": 1},
            {"type": "handoff", "config": {"text": "Atendente em seguida"}},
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

    coupon_message = (
        db_session.query(Message)
        .filter(
            Message.company_id == company_id,
            Message.conversation_id == conversation.id,
            Message.direction == MessageDirection.OUTBOUND,
            Message.text.like("%Código:%"),
        )
        .order_by(Message.created_at.desc())
        .first()
    )
    assert coupon_message is not None
    assert "PROMO10" in (coupon_message.text or "")

    db_session.refresh(older_valid)
    db_session.refresh(newer_expired)
    assert older_valid.current_uses == 1
    assert newer_expired.current_uses == 0

    redemption = (
        db_session.query(CouponRedemption)
        .filter(
            CouponRedemption.company_id == company_id,
            CouponRedemption.coupon_id == older_valid.id,
            CouponRedemption.contact_id == contact_id,
        )
        .first()
    )
    assert redemption is not None


@pytest.mark.asyncio
async def test_send_coupon_respects_limit_per_contact(db_session):
    company_id = "acme"
    contact_id = "5511777777777"

    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id=contact_id,
    )
    db_session.add(conversation)
    db_session.flush()

    coupon = Coupon(
        company_id=company_id,
        code="UNICO1",
        description="Limite por pessoa",
        discount_percent=15,
        max_uses_per_contact=1,
        is_active=True,
        valid_until="2099-12-31",
    )
    db_session.add(coupon)
    db_session.commit()

    flow = AutomationFlow(
        company_id=company_id,
        name="Fluxo Cupom Limite",
        description="Limite por pessoa",
        trigger_keywords=["cupom"],
        status=FlowStatus.ACTIVE,
        steps=[
            {"type": "send_coupon", "config": {}, "next_step": 1},
            {"type": "send_message", "config": {"text": "Fim"}},
            {"type": "handoff", "config": {"text": "Atendente"}},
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

    session_1 = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={},
    )
    db_session.add(session_1)
    db_session.commit()
    started_first = await engine.start_flow(session=session_1, flow_id=flow.id)
    assert started_first is True

    session_2 = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={},
    )
    db_session.add(session_2)
    db_session.commit()
    started_second = await engine.start_flow(session=session_2, flow_id=flow.id)
    assert started_second is True

    db_session.refresh(coupon)
    assert coupon.current_uses == 1

    no_coupon_message = (
        db_session.query(Message)
        .filter(
            Message.company_id == company_id,
            Message.conversation_id == conversation.id,
            Message.direction == MessageDirection.OUTBOUND,
            Message.text.like("%sem cupom ativo%"),
        )
        .order_by(Message.created_at.desc())
        .first()
    )
    assert no_coupon_message is not None
