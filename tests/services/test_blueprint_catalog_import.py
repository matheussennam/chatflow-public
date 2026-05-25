from __future__ import annotations

import json

from app.domain.models import CatalogItem
from app.services.blueprints.service import BlueprintService


def test_preview_import_normalizes_products_and_reports_warnings(db_session):
    service = BlueprintService(db_session)

    payload = {
        "templates": [],
        "flows": [],
        "products": [
            {
                "name": " Blusa Lua ",
                "category": "Blusa",
                "price": "R$ 99,90",
                "external_ref": "sku-1",
            },
            {
                "name": "Blusa Lua",
                "category": "blusa",
                "price": 109.5,
                "description": "Versão atualizada",
            },
            {"name": "", "price": "10"},
            {"name": "Sem Preco", "price": "n/a"},
            {
                "name": "Short Gabi",
                "category": "Short",
                "price_brl": "169,90",
            },
        ],
    }

    preview = service.preview_import(payload_text=json.dumps(payload))

    assert preview["summary"]["product_count"] == 2
    assert preview["products"][0]["name"] == "Blusa Lua"
    assert preview["products"][0]["price"] == "109.50"
    assert preview["products"][1]["name"] == "Short Gabi"
    assert any("duplicado" in warning.lower() for warning in preview["warnings"])
    assert any("obrigatório" in warning.lower() for warning in preview["warnings"])
    assert any("preço inválido" in warning.lower() for warning in preview["warnings"])


def test_apply_import_upserts_catalog_from_products_and_snapshot(db_session):
    service = BlueprintService(db_session)
    company_id = "acme"

    first_payload = {
        "templates": [],
        "flows": [],
        "products": [
            {
                "name": "Blusa Lua",
                "category": "blusa",
                "price": "99.90",
                "description": "Primeira versão",
            }
        ],
    }

    second_payload = {
        "templates": [],
        "flows": [],
        "catalog_snapshot": [
            {
                "name": "Blusa Lua",
                "category": "blusa",
                "price_brl": 129.9,
                "description": "Atualizada no snapshot",
            }
        ],
    }

    first_result = service.apply_import(
        company_id=company_id,
        payload_text=json.dumps(first_payload),
    )
    second_result = service.apply_import(
        company_id=company_id,
        payload_text=json.dumps(second_payload),
    )

    assert first_result["catalog"]["created"] == 1
    assert first_result["catalog"]["updated"] == 0
    assert first_result["catalog_applied"] == 1

    assert second_result["catalog"]["created"] == 0
    assert second_result["catalog"]["updated"] == 1
    assert second_result["catalog_applied"] == 1

    items = db_session.query(CatalogItem).filter(CatalogItem.company_id == company_id).all()
    assert len(items) == 1
    assert items[0].name == "Blusa Lua"
    assert items[0].price == "129.90"
    assert items[0].description == "Atualizada no snapshot"


def test_apply_import_legacy_payload_without_products_is_compatible(db_session):
    service = BlueprintService(db_session)
    company_id = "acme"

    payload = {
        "templates": [
            {
                "key": "hello",
                "name": "Olá",
                "match_mode": "contains",
                "match_value": "oi",
                "response_text": "Oi! Tudo bem?",
                "is_active": True,
            }
        ],
        "flows": [
            {
                "name": "Fluxo Simples",
                "description": "compat",
                "trigger_keywords": ["oi"],
                "status": "active",
                "steps": [
                    {"type": "send_message", "config": {"text": "Oi"}, "next_step": 1},
                    {"type": "handoff", "config": {"text": "Atendente"}},
                ],
            }
        ],
    }

    result = service.apply_import(
        company_id=company_id,
        payload_text=json.dumps(payload),
    )

    assert result["templates_applied"] == 1
    assert result["flows_applied"] == 1
    assert result["catalog_applied"] == 0
    assert result["catalog"]["created"] == 0
    assert result["catalog"]["updated"] == 0
