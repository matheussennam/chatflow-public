from __future__ import annotations

import hashlib
import hmac
import json

from app.core.config import get_settings
from app.domain.models import User


def _instagram_headers(body: bytes) -> dict[str, str]:
    settings = get_settings()
    headers = {"content-type": "application/json"}
    if settings.meta_app_secret:
        digest = hmac.new(settings.meta_app_secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
        headers["x-hub-signature-256"] = f"sha256={digest}"
    return headers


def test_instagram_webhook_creates_conversation_and_message(client, db_engine):
    from sqlalchemy.orm import Session as OrmSession

    settings = get_settings()

    with OrmSession(db_engine) as seed_db:
        seed_db.add(
            User(
                email="seed@demo.com",
                password_hash="x",
                company_id=settings.default_company_id,
                name="Seed",
                plan="starter",
            )
        )
        seed_db.commit()

    payload = {
        "entry": [
            {
                "messaging": [
                    {
                        "sender": {"id": "ig-user-123"},
                        "recipient": {"id": "ig-biz-999"},
                        "message": {"mid": "mid.123", "text": "oi instagram"},
                    }
                ]
            }
        ]
    }

    body = json.dumps(payload).encode("utf-8")
    response = client.post("/api/v1/webhooks/instagram", content=body, headers=_instagram_headers(body))
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "processed"
    assert data["conversation_id"]
    assert data["inbound_message_id"]


def test_instagram_webhook_unknown_company_returns_403(client):
    payload = {
        "entry": [
            {
                "messaging": [
                    {
                        "sender": {"id": "ig-user-123"},
                        "recipient": {"id": "ig-biz-999"},
                        "message": {"mid": "mid.404", "text": "oi instagram"},
                    }
                ]
            }
        ]
    }

    body = json.dumps(payload).encode("utf-8")
    response = client.post("/api/v1/webhooks/instagram", content=body, headers=_instagram_headers(body))
    assert response.status_code == 403
    body = response.json()
    assert body["error"]["code"] == "unknown_company"
