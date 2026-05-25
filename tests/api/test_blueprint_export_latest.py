from __future__ import annotations

import uuid


def _register_and_unlock_admin_mode(client):
    email = f"blueprint-export-{uuid.uuid4().hex[:8]}@example.com"
    register = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Blueprint Admin",
            "email": email,
            "password": "Senha1234",
            "plan": "starter",
        },
    )
    assert register.status_code == 201
    token = register.json()["token"]
    auth_headers = {"Authorization": f"Bearer {token}"}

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
    return {
        **auth_headers,
        "X-Admin-Mode-Token": admin_token,
    }


def test_export_latest_blueprint_json_uses_snapshot_when_available(client, monkeypatch):
    headers = _register_and_unlock_admin_mode(client)

    class _Snapshot:
        version = 7
        json_final = {"templates": [], "flows": [], "products": []}

    monkeypatch.setattr(
        "app.api.routers.admin_blueprints.H7MonitorService.get_latest_snapshot",
        lambda self, *, company_id: _Snapshot(),
    )

    response = client.get("/api/v1/admin/blueprints/export/latest", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["snapshot_version"] == 7
    assert body["json_final"]["products"] == []


def test_export_latest_blueprint_json_builds_when_missing_snapshot(client, monkeypatch):
    headers = _register_and_unlock_admin_mode(client)

    monkeypatch.setattr(
        "app.api.routers.admin_blueprints.H7MonitorService.get_latest_snapshot",
        lambda self, *, company_id: None,
    )
    monkeypatch.setattr(
        "app.api.routers.admin_blueprints.H7MonitorService.export_latest_json",
        lambda self, *, company_id: {"templates": [{"key": "oi"}], "flows": [], "products": []},
    )

    class _Snapshot:
        version = 1

    calls = {"count": 0}

    def _fake_get_latest(self, *, company_id):
        calls["count"] += 1
        return None if calls["count"] == 1 else _Snapshot()

    monkeypatch.setattr(
        "app.api.routers.admin_blueprints.H7MonitorService.get_latest_snapshot",
        _fake_get_latest,
    )

    response = client.get("/api/v1/admin/blueprints/export/latest", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["snapshot_version"] == 1
    assert body["json_final"]["templates"][0]["key"] == "oi"
