from __future__ import annotations

import uuid


def _register_and_unlock_admin_mode(client):
    email = f"automation-migrate-{uuid.uuid4().hex[:8]}@example.com"
    register = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Automation Admin",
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


def test_catalog_legacy_migration_rewrites_old_steps(client):
    headers = _register_and_unlock_admin_mode(client)

    legacy_flow_payload = {
        "name": "Legacy Catalog Flow",
        "description": "Old send_catalog style",
        "trigger_keywords": ["catalogo"],
        "steps": [
            {"type": "send_message", "config": {"text": "Oi"}},
            {"type": "send_catalog", "config": {}, "next_step": 2},
            {"type": "handoff", "config": {"text": "Transferindo"}},
        ],
        "status": "active",
    }
    create_legacy = client.post(
        "/api/v1/admin/automations",
        headers=headers,
        json=legacy_flow_payload,
    )
    assert create_legacy.status_code == 201
    legacy_flow_id = create_legacy.json()["id"]

    guided_flow_payload = {
        "name": "Guided Catalog Flow",
        "description": "Already guided catalog",
        "trigger_keywords": ["ver catalogo"],
        "steps": [
            {
                "type": "send_catalog",
                "config": {"view": "categories", "interactive": True, "variable": "catalog_category"},
                "next_step": 1,
            },
            {
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category_from": "catalog_category",
                    "variable": "catalog_product_id",
                },
                "next_step": 2,
            },
            {
                "type": "send_catalog",
                "config": {"view": "product_detail", "product_from": "catalog_product_id"},
                "next_step": 3,
            },
            {"type": "handoff", "config": {"text": "Transferindo"}},
        ],
        "status": "active",
    }
    create_guided = client.post(
        "/api/v1/admin/automations",
        headers=headers,
        json=guided_flow_payload,
    )
    assert create_guided.status_code == 201
    guided_flow_id = create_guided.json()["id"]

    migrate = client.post(
        "/api/v1/admin/automations/migrations/catalog-guided",
        headers=headers,
    )
    assert migrate.status_code == 200
    migration = migrate.json()
    assert migration["scanned"] == 2
    assert migration["migrated"] == 2
    assert migration["unchanged"] == 0
    assert migration["failed"] == 0

    legacy_after = client.get(
        f"/api/v1/admin/automations/{legacy_flow_id}",
        headers=headers,
    )
    assert legacy_after.status_code == 200
    steps = legacy_after.json()["steps"]
    assert len(steps) == 5
    assert steps[1]["type"] == "send_catalog"
    assert steps[1]["config"]["view"] == "categories"
    assert steps[2]["type"] == "send_catalog"
    assert steps[2]["config"]["view"] == "products"
    assert steps[3]["type"] == "send_catalog"
    assert steps[3]["config"]["view"] == "product_detail"
    assert steps[4]["type"] == "handoff"

    guided_after = client.get(
        f"/api/v1/admin/automations/{guided_flow_id}",
        headers=headers,
    )
    assert guided_after.status_code == 200
    guided_steps = guided_after.json()["steps"]
    assert guided_steps[0]["type"] == "send_buttons"
    assert set(guided_steps[0]["on_response"].keys()) == {"categories", "promotions", "payment"}


def test_catalog_migration_rewrites_news_labels_and_supports_dry_run(client):
    headers = _register_and_unlock_admin_mode(client)

    flow_payload = {
        "name": "Flow com novidades",
        "description": "Menu antigo com novidades",
        "trigger_keywords": ["oi"],
        "steps": [
            {
                "type": "send_buttons",
                "config": {
                    "text": "Quer ver novidades?",
                    "buttons": [
                        {"id": "see_news", "title": "Ver novidades"},
                        {"id": "human_now", "title": "Falar com atendente"},
                    ],
                },
                "on_response": {"see_news": 1, "human_now": 3},
            },
            {
                "type": "send_message",
                "config": {"text": "Perfeito! Vou mostrar novidades agora."},
                "next_step": 2,
            },
            {"type": "handoff", "config": {"text": "Conectando..."}},
            {"type": "handoff", "config": {"text": "Conectando atendente..."}},
        ],
        "status": "active",
    }
    created = client.post("/api/v1/admin/automations", headers=headers, json=flow_payload)
    assert created.status_code == 201
    flow_id = created.json()["id"]

    dry_run = client.post(
        "/api/v1/admin/automations/migrations/catalog-guided?dry_run=true",
        headers=headers,
    )
    assert dry_run.status_code == 200
    dry_data = dry_run.json()
    assert dry_data["dry_run"] is True
    assert dry_data["migrated"] == 1

    original_after_dry_run = client.get(f"/api/v1/admin/automations/{flow_id}", headers=headers)
    assert original_after_dry_run.status_code == 200
    original_steps = original_after_dry_run.json()["steps"]
    assert original_steps[0]["config"]["buttons"][0]["id"] == "see_news"
    assert "novidades" in original_steps[0]["config"]["buttons"][0]["title"].lower()

    apply_run = client.post(
        "/api/v1/admin/automations/migrations/catalog-guided",
        headers=headers,
    )
    assert apply_run.status_code == 200
    apply_data = apply_run.json()
    assert apply_data["dry_run"] is False
    assert apply_data["migrated"] == 1

    migrated_flow = client.get(f"/api/v1/admin/automations/{flow_id}", headers=headers)
    assert migrated_flow.status_code == 200
    steps = migrated_flow.json()["steps"]
    assert steps[0]["config"]["buttons"][0]["id"] == "see_catalog"
    assert "catálogo" in steps[0]["config"]["buttons"][0]["title"].lower()
    assert "see_catalog" in steps[0]["on_response"]
    assert "see_news" not in steps[0]["on_response"]
    assert "catálogo" in steps[1]["config"]["text"].lower()


def test_catalog_migration_injects_catalog_hub_when_route_targets_categories(client):
    headers = _register_and_unlock_admin_mode(client)

    flow_payload = {
        "name": "Catalogo Direto",
        "description": "Entrava direto em categorias",
        "trigger_keywords": ["catalogo"],
        "steps": [
            {
                "type": "send_buttons",
                "config": {
                    "text": "Menu principal",
                    "buttons": [
                        {"id": "catalog", "title": "Ver catálogo"},
                        {"id": "help", "title": "Falar com atendente"},
                    ],
                },
                "on_response": {"catalog": 1, "help": 6},
            },
            {
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "catalog_category",
                    "show_only_active": True,
                },
                "next_step": 2,
            },
            {
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category_from": "catalog_category",
                    "variable": "catalog_product_id",
                    "show_only_active": True,
                },
                "next_step": 3,
            },
            {
                "type": "send_catalog",
                "config": {
                    "view": "product_detail",
                    "product_from": "catalog_product_id",
                    "show_only_active": True,
                },
                "next_step": 4,
            },
            {"type": "send_message", "config": {"text": "Outro passo"}, "next_step": 5},
            {"type": "send_message", "config": {"text": "Outro passo 2"}, "next_step": 6},
            {"type": "handoff", "config": {"text": "Conectando atendente..."}},
        ],
        "status": "active",
    }
    created = client.post("/api/v1/admin/automations", headers=headers, json=flow_payload)
    assert created.status_code == 201
    flow_id = created.json()["id"]

    migrated = client.post(
        "/api/v1/admin/automations/migrations/catalog-guided",
        headers=headers,
    )
    assert migrated.status_code == 200
    assert migrated.json()["migrated"] == 1

    flow_after = client.get(f"/api/v1/admin/automations/{flow_id}", headers=headers)
    assert flow_after.status_code == 200
    steps = flow_after.json()["steps"]

    # Hub injected at original catalog entry point.
    assert steps[1]["type"] == "send_buttons"
    assert set(steps[1]["on_response"].keys()) == {"categories", "promotions", "payment"}
    assert steps[2]["type"] == "send_catalog"
    assert steps[2]["config"]["view"] == "categories"
    assert steps[3]["type"] == "send_catalog"
    assert steps[3]["config"]["view"] == "products"
    assert steps[4]["type"] == "send_catalog"
    assert steps[4]["config"]["view"] == "product_detail"
    assert steps[4]["config"]["promotions_only"] is True
    assert steps[5]["type"] == "send_message"
    assert "pix" in steps[5]["config"]["text"].lower()
    assert steps[6]["type"] == "send_catalog"
    assert steps[6]["config"]["view"] == "categories"
    assert steps[6]["config"].get("promotions_only") is not True
