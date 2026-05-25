from __future__ import annotations

from app.services.blueprints.compiler import compile_flow


def test_compile_flow_maps_end_to_terminal_send_message():
    compiled = compile_flow(
        {
            "name": "Teste End",
            "steps": [
                {
                    "id": "start",
                    "type": "send_message",
                    "config": {"text": "Oi"},
                    "next": "bye",
                },
                {
                    "id": "bye",
                    "type": "end",
                    "config": {"text": "Encerrando"},
                },
            ],
        }
    )

    end_step = compiled["steps"][1]
    assert end_step["type"] == "send_message"
    assert end_step["config"]["text"] == "Encerrando"
    assert end_step["config"]["terminal"] is True


def test_compile_flow_marks_bye_send_message_without_next_as_terminal():
    compiled = compile_flow(
        {
            "name": "Teste Bye",
            "steps": [
                {
                    "id": "menu",
                    "type": "send_buttons",
                    "config": {"text": "Escolha", "buttons": [{"id": "finish", "title": "Encerrar"}]},
                    "branches": {"finish": "bye"},
                },
                {
                    "id": "bye",
                    "type": "send_message",
                    "config": {"text": "Perfeito! Quando quiser, e so chamar."},
                },
                {
                    "id": "fallback_like",
                    "type": "send_message",
                    "config": {"text": "Nao tenho certeza se entendi 😅"},
                },
            ],
        }
    )

    bye_step = compiled["steps"][1]
    assert bye_step["type"] == "send_message"
    assert bye_step["config"]["terminal"] is True
