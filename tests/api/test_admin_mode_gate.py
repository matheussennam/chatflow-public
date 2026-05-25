from __future__ import annotations

import uuid

import app.api.routers.admin_settings as admin_settings_router


def _register_and_auth_headers(client):
    email = f"admin-mode-{uuid.uuid4().hex[:8]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Teste Admin",
            "email": email,
            "password": "Senha1234",
            "plan": "starter",
        },
    )
    assert response.status_code == 201
    token = response.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_admin_mode_required_for_advanced_routes(client):
    auth_headers = _register_and_auth_headers(client)

    blocked = client.get("/api/v1/admin/templates", headers=auth_headers)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "admin_mode_required"

    setup = client.post(
        "/api/v1/admin/settings/admin-mode/setup",
        headers=auth_headers,
        json={"password": "Admin1234"},
    )
    assert setup.status_code == 200
    assert setup.json()["admin_mode_configured"] is True

    settings_list = client.get("/api/v1/admin/settings", headers=auth_headers)
    assert settings_list.status_code == 200
    keys = {item["key"] for item in settings_list.json()}
    assert "admin_mode_password_hash" not in keys

    unlock = client.post(
        "/api/v1/admin/settings/admin-mode/unlock",
        headers=auth_headers,
        json={"password": "Admin1234"},
    )
    assert unlock.status_code == 200
    admin_token = unlock.json()["admin_mode_token"]

    allowed_headers = {
        **auth_headers,
        "X-Admin-Mode-Token": admin_token,
    }
    allowed = client.get("/api/v1/admin/templates", headers=allowed_headers)
    assert allowed.status_code == 200
    assert isinstance(allowed.json(), list)

    monitor_blocked = client.get("/api/v1/admin/settings/h7-monitor/status", headers=auth_headers)
    assert monitor_blocked.status_code == 403
    assert monitor_blocked.json()["error"]["code"] == "admin_mode_required"

    monitor_allowed = client.get("/api/v1/admin/settings/h7-monitor/status", headers=allowed_headers)
    assert monitor_allowed.status_code == 200
    payload = monitor_allowed.json()
    assert "last_run" in payload
    assert "next_run_at" in payload
    assert "recent_failures_count" in payload


def test_h7_monitor_status_fallback_when_service_fails(client, monkeypatch):
    auth_headers = _register_and_auth_headers(client)
    setup = client.post(
        "/api/v1/admin/settings/admin-mode/setup",
        headers=auth_headers,
        json={"password": "Admin1234"},
    )
    assert setup.status_code == 200
    unlock = client.post(
        "/api/v1/admin/settings/admin-mode/unlock",
        headers=auth_headers,
        json={"password": "Admin1234"},
    )
    assert unlock.status_code == 200
    admin_token = unlock.json()["admin_mode_token"]
    allowed_headers = {
        **auth_headers,
        "X-Admin-Mode-Token": admin_token,
    }

    def _boom(self, *, company_id: str):
        raise RuntimeError("boom")

    monkeypatch.setattr(admin_settings_router.H7MonitorService, "status", _boom)
    response = client.get("/api/v1/admin/settings/h7-monitor/status", headers=allowed_headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["last_run"] is None
    assert payload["next_run_at"] is None
    assert payload["recent_failures_count"] == 0
