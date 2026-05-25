from __future__ import annotations

from app.api.routers.webhooks_whatsapp import parse_whatsapp_payload


def test_parse_whatsapp_payload_ignores_from_me() -> None:
    payload = {
        "event": "MESSAGES_UPSERT",
        "instance": "demo-company",
        "data": {
            "key": {
                "remoteJid": "5511999999999@s.whatsapp.net",
                "id": "ABCD1234",
                "fromMe": True,
            },
            "message": {"conversation": "oi"},
        },
    }

    assert parse_whatsapp_payload(payload) is None


def test_parse_whatsapp_payload_extracts_list_response_selected_row_id() -> None:
    payload = {
        "event": "MESSAGES_UPSERT",
        "instance": "demo-company",
        "data": {
            "key": {
                "remoteJid": "5511999999999@s.whatsapp.net",
                "id": "ABCD1234",
                "fromMe": False,
            },
            "message": {
                "listResponseMessage": {
                    "title": "Camisas",
                    "singleSelectReply": {"selectedRowId": "prod_f3b3"},
                }
            },
        },
    }

    parsed = parse_whatsapp_payload(payload)
    assert parsed is not None
    assert parsed.contact_id == "5511999999999"
    assert parsed.text == "prod_f3b3"


def test_parse_whatsapp_payload_extracts_buttons_response_selected_id() -> None:
    payload = {
        "event": "MESSAGES_UPSERT",
        "instance": "demo-company",
        "data": {
            "key": {
                "remoteJid": "5511999999999@s.whatsapp.net",
                "id": "ABCD1234",
                "fromMe": False,
            },
            "message": {
                "buttonsResponseMessage": {
                    "selectedButtonId": "see_catalog",
                    "selectedDisplayText": "Ver catálogo",
                }
            },
        },
    }

    parsed = parse_whatsapp_payload(payload)
    assert parsed is not None
    assert parsed.text == "see_catalog"
