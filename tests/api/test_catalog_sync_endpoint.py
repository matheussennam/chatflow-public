from __future__ import annotations

import uuid

from app.services.h7_monitor_service import H7MonitorRunResult


def _register_and_unlock_admin_mode(client):
    email = f"catalog-sync-{uuid.uuid4().hex[:8]}@example.com"
    register = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Sync Admin",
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


def test_catalog_sync_h7_endpoint_returns_counts(client, monkeypatch):
    headers = _register_and_unlock_admin_mode(client)

    def fake_run_sync(
        self,
        *,
        company_id,
        trigger,
        publish_mode,
        scope,
        upsert,
        only_active,
        deactivate_missing,
        fail_safe_min_ratio,
    ):
        assert company_id
        assert trigger == "manual"
        assert publish_mode == "auto_and_json"
        assert scope == "full"
        assert upsert is True
        assert only_active is True
        assert deactivate_missing is True
        assert fail_safe_min_ratio == 0.5
        return H7MonitorRunResult(
            run_id="run-123",
            status="success",
            snapshot_version=12,
            published=True,
            next_run_at="2026-03-06T12:00:00+00:00",
            counts={
                "scanned": 124,
                "created": 80,
                "updated": 20,
                "deactivated": 7,
                "unchanged": 17,
                "skipped": 24,
                "categories_count": 8,
                "products_count": 100,
                "promo_detected_count": 37,
            },
            warnings=["produto sem preco"],
            payload_hash="abc123",
        )

    monkeypatch.setattr(
        "app.api.routers.admin_catalog.H7MonitorService.run_sync",
        fake_run_sync,
    )

    response = client.post(
        "/api/v1/admin/catalog/sync/h7",
        headers=headers,
        json={"upsert": True, "only_active": True},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["run_id"] == "run-123"
    assert body["status"] == "success"
    assert body["published"] is True
    assert body["snapshot_version"] == 12
    assert body["payload_hash"] == "abc123"
    assert body["scanned"] == 124
    assert body["created"] == 80
    assert body["updated"] == 20
    assert body["deactivated"] == 7
    assert body["unchanged"] == 17
    assert body["skipped"] == 24
    assert body["categories_count"] == 8
    assert body["products_count"] == 100
    assert body["promo_detected_count"] == 37
    assert body["promo_rule_used"] == "sale_or_off"


def test_catalog_sync_status_runs_and_rollback_endpoints(client, monkeypatch):
    headers = _register_and_unlock_admin_mode(client)

    def fake_status(self, *, company_id):
        assert company_id
        return {
            "last_run": {
                "id": "run-001",
                "company_id": company_id,
                "trigger": "scheduled",
                "publish_mode": "auto_and_json",
                "scope": "full",
                "status": "success",
                "started_at": "2026-03-06T00:00:00+00:00",
                "finished_at": "2026-03-06T00:00:12+00:00",
                "duration_ms": 12000,
                "scanned": 140,
                "created": 5,
                "updated": 9,
                "deactivated": 2,
                "unchanged": 120,
                "skipped": 4,
                "categories_count": 8,
                "products_count": 132,
                "promo_detected_count": 31,
                "warnings": [],
                "error_message": None,
                "snapshot_version": 4,
                "payload_hash": "hash1",
            },
            "next_run_at": "2026-03-06T06:00:00+00:00",
            "recent_failures": [],
        }

    def fake_list_runs(self, *, company_id, limit):
        assert company_id
        assert limit == 20
        return []

    def fake_rollback(self, *, company_id, version):
        assert company_id
        assert version == 3
        return {
            "restored_from_version": 3,
            "restored_to_version": 5,
            "run_id": "run-rollback-1",
        }

    monkeypatch.setattr("app.api.routers.admin_catalog.H7MonitorService.status", fake_status)
    monkeypatch.setattr("app.api.routers.admin_catalog.H7MonitorService.list_runs", fake_list_runs)
    monkeypatch.setattr("app.api.routers.admin_catalog.H7MonitorService.rollback_to_snapshot", fake_rollback)

    status_response = client.get("/api/v1/admin/catalog/sync/h7/status", headers=headers)
    assert status_response.status_code == 200
    status_body = status_response.json()
    assert status_body["last_run"]["id"] == "run-001"
    assert status_body["next_run_at"] == "2026-03-06T06:00:00+00:00"

    runs_response = client.get("/api/v1/admin/catalog/sync/h7/runs", headers=headers)
    assert runs_response.status_code == 200
    assert runs_response.json() == []

    rollback_response = client.post(
        "/api/v1/admin/catalog/sync/h7/rollback",
        headers=headers,
        json={"version": 3},
    )
    assert rollback_response.status_code == 200
    rollback_body = rollback_response.json()
    assert rollback_body["restored_from_version"] == 3
    assert rollback_body["restored_to_version"] == 5
    assert rollback_body["run_id"] == "run-rollback-1"


def test_catalog_purge_all_requires_confirmation_and_deletes(client):
    headers = _register_and_unlock_admin_mode(client)

    # Seed items
    for i in range(3):
        response = client.post(
            "/api/v1/admin/catalog",
            headers=headers,
            json={
                "name": f"Produto {i}",
                "price": "99.90",
                "description": "teste",
                "category": "camisas",
                "is_active": True,
            },
        )
        assert response.status_code == 201

    invalid = client.delete(
        "/api/v1/admin/catalog/purge-all",
        headers=headers,
    )
    assert invalid.status_code == 422

    ok = client.delete(
        "/api/v1/admin/catalog/purge-all?confirm=EXCLUIR%20CATALOGO",
        headers=headers,
    )
    assert ok.status_code == 200
    assert ok.json()["deleted"] == 3

    remaining = client.get("/api/v1/admin/catalog", headers=headers)
    assert remaining.status_code == 200
    assert remaining.json() == []


def test_catalog_promotions_filter_and_bulk_delete(client):
    headers = _register_and_unlock_admin_mode(client)

    payloads = [
        {
            "name": "Camisa OFF VERDE",
            "price": "109.90",
            "description": "promocional por nome",
            "category": "Camisas",
            "image_url": "https://example.com/camisa.jpg",
            "is_active": True,
        },
        {
            "name": "Bermuda Riviera",
            "price": "149.90",
            "description": "promocional por categoria",
            "category": "Sale",
            "image_url": "https://example.com/bermuda.jpg",
            "is_active": True,
        },
        {
            "name": "Camiseta Básica",
            "price": "89.90",
            "description": "sem promoção",
            "category": "Camisetas",
            "image_url": "https://example.com/camiseta.jpg",
            "is_active": True,
        },
    ]
    created_ids: list[str] = []
    for payload in payloads:
        response = client.post("/api/v1/admin/catalog", headers=headers, json=payload)
        assert response.status_code == 201
        created_ids.append(response.json()["id"])

    # Marca um item como promocional via slug /sale no metadata_json.
    # Como o endpoint de create não recebe metadata_json, este caso é coberto
    # no serviço de sync; aqui validamos os dois critérios mais comuns.
    promo_list = client.get("/api/v1/admin/catalog?promotions_only=true", headers=headers)
    assert promo_list.status_code == 200
    promos = promo_list.json()
    promo_names = {item["name"] for item in promos}
    assert "Camisa OFF VERDE" in promo_names
    assert "Bermuda Riviera" in promo_names
    assert "Camiseta Básica" not in promo_names

    to_delete = [created_ids[0], created_ids[1]]
    bulk = client.post(
        "/api/v1/admin/catalog/bulk-delete",
        headers=headers,
        json={"ids": to_delete},
    )
    assert bulk.status_code == 200
    assert bulk.json()["deleted_count"] == 2

    remaining = client.get("/api/v1/admin/catalog", headers=headers)
    assert remaining.status_code == 200
    assert len(remaining.json()) == 1
    assert remaining.json()[0]["name"] == "Camiseta Básica"
