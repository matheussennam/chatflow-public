from __future__ import annotations

import hashlib
import hmac
import json

from app.core.config import get_settings
from app.domain.models import User


def test_whatsapp_webhook_creates_conversation_and_message(client, db_engine):
    # Seed a user with company_id="acme" so the webhook company validation passes
    from sqlalchemy.orm import Session as OrmSession

    with OrmSession(db_engine) as seed_db:
        seed_db.add(
            User(
                email="seed@acme.com",
                password_hash="x",
                company_id="acme",
                name="Seed",
                plan="starter",
            )
        )
        seed_db.commit()

    payload = {
        "company_id": "acme",
        "contact_id": "5511999999999",
        "message_id": "wamid.test.123",
        "text": "preciso do boleto",
        "thread_id": "wa-thread-1",
        "metadata": {"source": "test"},
    }

    settings = get_settings()
    body = json.dumps(payload).encode("utf-8")
    headers = {"content-type": "application/json"}
    if settings.meta_app_secret:
        digest = hmac.new(settings.meta_app_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
        headers["x-hub-signature-256"] = f"sha256={digest}"

    response = client.post("/api/v1/webhooks/whatsapp", content=body, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "processed"
    assert body["conversation_id"]
    assert body["inbound_message_id"]
