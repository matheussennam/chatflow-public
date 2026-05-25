from __future__ import annotations

from app.core.config import get_settings


def test_whatsapp_verify_root_route(client):
    settings = get_settings()
    response = client.get(
        "/api/v1/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": settings.whatsapp_verify_token,
            "hub.challenge": "challenge-ok",
        },
    )
    assert response.status_code == 200
    assert response.text == "challenge-ok"


def test_whatsapp_verify_legacy_route(client):
    settings = get_settings()
    response = client.get(
        "/api/v1/webhooks/whatsapp/verify",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": settings.whatsapp_verify_token,
            "hub.challenge": "challenge-ok-legacy",
        },
    )
    assert response.status_code == 200
    assert response.text == "challenge-ok-legacy"
