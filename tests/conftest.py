from __future__ import annotations

import os
import uuid

os.environ.setdefault("ENVIRONMENT", "test")

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies import get_db, get_instagram_inbound_message_service, get_whatsapp_inbound_message_service
from app.domain.models import Base
from app.integrations.whatsapp_client import SendResult
from app.main import create_app
from app.services.handoff_service import HandoffService
from app.services.inbound_message_service import InboundMessageService
from app.services.template_router_service import TemplateRouterService


class FakeSenderClient:
    async def send_text(self, *, company_id: str, contact_id: str, text: str, reply_to_message_id=None):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")

    async def send_buttons(self, **kwargs):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")

    async def send_list(self, **kwargs):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")


@pytest.fixture()
def db_engine():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(db_engine):
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_engine):
    # Reset rate limiters between tests to avoid cross-test 429s
    from app.api.routers.admin_auth import _auth_limiter
    from app.api.routers.admin_settings import _admin_unlock_limiter

    _auth_limiter._events.clear()
    _admin_unlock_limiter._events.clear()

    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app()

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    def override_wa(db: Session = Depends(override_get_db)):
        return InboundMessageService(
            session=db,
            template_router_service=TemplateRouterService(db),
            handoff_service=HandoffService(db),
            sender_client=FakeSenderClient(),
        )

    def override_ig(db: Session = Depends(override_get_db)):
        return InboundMessageService(
            session=db,
            template_router_service=TemplateRouterService(db),
            handoff_service=HandoffService(db),
            sender_client=FakeSenderClient(),
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_whatsapp_inbound_message_service] = override_wa
    app.dependency_overrides[get_instagram_inbound_message_service] = override_ig

    with TestClient(app) as tc:
        yield tc
