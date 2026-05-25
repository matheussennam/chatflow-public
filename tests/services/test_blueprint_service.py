from __future__ import annotations

import json

from app.domain.models import AutomationFlow, Template
from app.services.blueprints.service import BlueprintService


def test_preview_import_accepts_json_final_flowsteps(db_session):
    service = BlueprintService(db_session)

    payload = {
        "templates": [
            {
                "key": "welcome_loja",
                "name": "Boas-vindas",
                "channel": "whatsapp",
                "match_mode": "contains",
                "match_value": "oi",
                "response_text": "Oi! Tudo bem? 😊",
                "priority": 100,
                "is_active": True,
                "variations_user_messages": ["olá", "bom dia"],
            }
        ],
        "flow_name": "Fluxo Humanizado",
        "trigger_keywords": ["ajuda", "oi"],
        "flowSteps": [
            {
                "state_id": "start",
                "type": "message",
                "config": {"text": "Oi! Tudo bem?"},
                "next_step": "ask_name",
            },
            {
                "state_id": "ask_name",
                "type": "question",
                "config": {"text": "Qual é o seu nome?"},
                "on_response": {"extract": {"save_to": "user.name"}},
                "next_step": "menu_main",
            },
            {
                "state_id": "menu_main",
                "type": "menu",
                "config": {
                    "text": "Escolha uma opção:",
                    "options": [
                        {"id": "visit", "label": "Visitar loja"},
                        {"id": "human", "label": "Falar com atendente"},
                    ],
                },
                "on_response": {"routes": {"visit": "end_step", "human": "handoff_step"}},
            },
            {
                "state_id": "handoff_step",
                "type": "handoff",
                "config": {"text": "Claro! Vou te conectar com um atendente agora 😊"},
            },
            {
                "state_id": "end_step",
                "type": "end",
                "config": {"text": "Perfeito! Qualquer coisa é só chamar."},
            },
        ],
    }

    preview = service.preview_import(payload_text=json.dumps(payload))

    assert preview["detected_format"] == "json_final_flowsteps"
    assert preview["summary"]["template_count"] == 3
    assert preview["summary"]["flow_count"] == 1
    assert preview["summary"]["product_count"] == 0
    assert preview["flows"][0]["name"] == "Fluxo Humanizado"
    assert preview["flows"][0]["steps"][1]["type"] == "ask_question"
    assert preview["flows"][0]["steps"][1]["config"]["variable"] == "name"
    assert isinstance(preview["flows"][0]["steps"][2]["on_response"]["visit"], int)


def test_apply_import_upserts_templates_and_flows(db_session):
    service = BlueprintService(db_session)
    company_id = "acme"

    first_payload = {
        "templates": [
            {
                "key": "welcome_loja",
                "name": "Boas-vindas",
                "channel": "whatsapp",
                "match_mode": "contains",
                "match_value": "oi",
                "response_text": "Oi! Tudo bem?",
                "priority": 100,
                "is_active": True,
            }
        ],
        "flows": [
            {
                "name": "Fluxo Atendimento",
                "description": "Primeira versao",
                "trigger_keywords": ["oi"],
                "status": "active",
                "steps": [
                    {"type": "send_message", "config": {"text": "Oi!"}, "next_step": 1},
                    {"type": "handoff", "config": {"text": "Vou te conectar com um atendente 😊"}},
                ],
            }
        ],
    }

    second_payload = {
        "templates": [
            {
                "key": "welcome_loja",
                "name": "Boas-vindas Atualizada",
                "channel": "whatsapp",
                "match_mode": "contains",
                "match_value": "oi",
                "response_text": "Oi! Tudo bem? Como posso te ajudar hoje?",
                "priority": 120,
                "is_active": True,
            }
        ],
        "flows": [
            {
                "name": "Fluxo Atendimento",
                "description": "Versao atualizada",
                "trigger_keywords": ["oi", "ola"],
                "status": "active",
                "steps": [
                    {"type": "send_message", "config": {"text": "Oi! Tudo bem?"}, "next_step": 1},
                    {"type": "handoff", "config": {"text": "Vou te conectar com um atendente 😊"}},
                ],
            }
        ],
    }

    first_result = service.apply_import(
        company_id=company_id,
        payload_text=json.dumps(first_payload),
        upsert_flows=True,
        activate_flows=True,
    )
    second_result = service.apply_import(
        company_id=company_id,
        payload_text=json.dumps(second_payload),
        upsert_flows=True,
        activate_flows=True,
    )

    assert first_result["templates"]["created"] == 1
    assert first_result["flows"]["created"] == 1
    assert second_result["templates"]["updated"] == 1
    assert second_result["flows"]["updated"] == 1
    assert first_result["catalog_applied"] == 0
    assert second_result["catalog_applied"] == 0

    assert db_session.query(Template).filter(Template.company_id == company_id).count() == 1
    assert db_session.query(AutomationFlow).filter(AutomationFlow.company_id == company_id).count() == 1

    template = db_session.query(Template).filter(Template.company_id == company_id).first()
    flow = db_session.query(AutomationFlow).filter(AutomationFlow.company_id == company_id).first()

    assert template is not None
    assert flow is not None
    assert template.name == "Boas-vindas Atualizada"
    assert flow.description == "Versao atualizada"


def test_preview_import_accepts_markdown_fence_and_extra_text(db_session):
    service = BlueprintService(db_session)
    payload_obj = {
        "templates": [
            {
                "key": "hello",
                "name": "Saudacao",
                "channel": "whatsapp",
                "match_mode": "contains",
                "match_value": "oi",
                "response_text": "Oi! Tudo bem?",
                "priority": 100,
                "is_active": True,
            }
        ],
        "flows": [
            {
                "name": "Fluxo Simples",
                "description": "teste",
                "trigger_keywords": ["oi"],
                "steps": [
                    {"type": "send_message", "config": {"text": "Oi"}, "next_step": 1},
                    {"type": "handoff", "config": {"text": "Atendente"}},
                ],
                "status": "active",
            }
        ],
    }

    pasted = (
        "Aqui está o JSON:\n```json\n"
        + json.dumps(payload_obj, ensure_ascii=False, indent=2)
        + "\n```\n\nPode importar esse aqui."
    )

    preview = service.preview_import(payload_text=pasted)
    assert preview["summary"]["template_count"] == 1
    assert preview["summary"]["flow_count"] == 1
    assert preview["summary"]["product_count"] == 0
