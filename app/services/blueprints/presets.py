"""Curated blueprint presets for specific niches.

Each niche provides:
- templates: entries compatible with TemplateCreateRequest
- flows: named-state flows (compiled by services/blueprints/compiler.py)
"""

from __future__ import annotations

# ── Clothing Store Templates (human and short) ─────────────────────

CLOTHING_STORE_TEMPLATES: list[dict] = [
    {
        "key": "hello_oi",
        "name": "Saudacao Oi",
        "match_mode": "contains",
        "match_value": "oi",
        "channel": "whatsapp",
        "response_text": ("Oi! Tudo bem? 😊\nAntes de te passar os detalhes, qual e o seu nome?"),
        "priority": 320,
        "is_active": True,
    },
    {
        "key": "hello_bom_dia",
        "name": "Saudacao Bom Dia",
        "match_mode": "contains",
        "match_value": "bom dia",
        "channel": "whatsapp",
        "response_text": ("Bom dia! Tudo bem? 😊\nAntes de te passar os detalhes, qual e o seu nome?"),
        "priority": 320,
        "is_active": True,
    },
    {
        "key": "hello_boa_tarde",
        "name": "Saudacao Boa Tarde",
        "match_mode": "contains",
        "match_value": "boa tarde",
        "channel": "whatsapp",
        "response_text": "Boa tarde! Que bom te ver por aqui 😊 Qual e o seu nome?",
        "priority": 315,
        "is_active": True,
    },
    {
        "key": "hello_boa_noite",
        "name": "Saudacao Boa Noite",
        "match_mode": "contains",
        "match_value": "boa noite",
        "channel": "whatsapp",
        "response_text": "Boa noite! Sem problemas com o horario 😊 Qual e o seu nome?",
        "priority": 315,
        "is_active": True,
    },
    {
        "key": "faq_horario",
        "name": "Horario de Funcionamento",
        "match_mode": "contains",
        "match_value": "horario",
        "channel": "whatsapp",
        "response_text": (
            "Claro! Nosso horario e de segunda a sabado, das 9h as 19h 🕘\n"
            "Se quiser, ja te ajudo a escolher o melhor horario para vir."
        ),
        "priority": 250,
        "is_active": True,
    },
    {
        "key": "faq_endereco",
        "name": "Endereco da Loja",
        "match_mode": "contains",
        "match_value": "endereco",
        "channel": "whatsapp",
        "response_text": (
            "Perfeito! Nossa loja fica na Rua Exemplo, 123 - Centro, Salvador/BA 📍\n"
            "Se quiser, te mando referencia de chegada."
        ),
        "priority": 240,
        "is_active": True,
    },
    {
        "key": "faq_retirada",
        "name": "Retirada de Pedido",
        "match_mode": "contains",
        "match_value": "retirar pedido",
        "channel": "whatsapp",
        "response_text": ("Otimo! Me passa o numero do pedido e o horario que voce prefere retirar 🙌"),
        "priority": 270,
        "is_active": True,
    },
    {
        "key": "faq_catalogo",
        "name": "Catalogo",
        "match_mode": "contains",
        "match_value": "catalogo",
        "channel": "whatsapp",
        "response_text": (
            "Que bom! Posso abrir nosso catalogo por categoria agora 😍\n"
            'Me manda "catalogo" e eu ja te mostro as pecas.'
        ),
        "priority": 260,
        "is_active": True,
    },
    {
        "key": "faq_catalogo_alias_novidades",
        "name": "Catalogo (alias novidades)",
        "match_mode": "contains",
        "match_value": "novidades",
        "channel": "whatsapp",
        "response_text": ("Perfeito! Vou abrir nosso catalogo por categoria agora 👇"),
        "priority": 259,
        "is_active": True,
    },
    {
        "key": "faq_pagamento",
        "name": "Metodo de Pagamento",
        "match_mode": "contains",
        "match_value": "pagamento",
        "channel": "whatsapp",
        "response_text": (
            "Temos essas formas de pagamento:\n"
            "• PIX\n• Cartao de credito\n• Cartao de debito\n"
            "Se quiser, te ajudo a finalizar por aqui 😊"
        ),
        "priority": 258,
        "is_active": True,
    },
    {
        "key": "fallback_horario_apology",
        "name": "Empatia Horario",
        "match_mode": "contains",
        "match_value": "desculpa",
        "channel": "whatsapp",
        "response_text": "Sem problemas quanto ao horario! Estou aqui para ajudar 😊",
        "priority": 220,
        "is_active": True,
    },
    {
        "key": "human_handoff",
        "name": "Falar com Atendente",
        "match_mode": "contains",
        "match_value": "atendente",
        "channel": "whatsapp",
        "response_text": "Claro! Vou te conectar com um atendente agora 😊",
        "priority": 400,
        "is_active": True,
    },
]


# ── Clothing Store Flows (named-state format) ──────────────────────

CLOTHING_STORE_FLOWS: list[dict] = [
    {
        "name": "Atendimento Humanizado Loja",
        "description": "Fluxo principal: nome, retirada, catalogo guiado, promocoes e handoff",
        "trigger_keywords": [
            "oi",
            "ola",
            "bom dia",
            "boa tarde",
            "boa noite",
            "comecar",
            "ajuda",
            "catalogo",
            "novidades",
            "promocao",
            "pagamento",
            "pix",
        ],
        "status": "active",
        "steps": [
            {
                "id": "welcome",
                "type": "send_message",
                "config": {"text": "Oi! Tudo bem? 😊"},
                "next": "ask_name",
            },
            {
                "id": "ask_name",
                "type": "ask_question",
                "config": {"text": "Antes de te passar os detalhes, qual e o seu nome?", "variable": "name"},
                "next": "greet_name",
            },
            {
                "id": "greet_name",
                "type": "send_message",
                "config": {"text": "Prazer, {{name}}! 😃"},
                "next": "menu_main",
            },
            {
                "id": "menu_main",
                "type": "send_buttons",
                "config": {
                    "text": "Como posso te ajudar agora?",
                    "buttons": [
                        {"id": "pickup", "title": "Retirar pedido"},
                        {"id": "catalog", "title": "Ver catalogo"},
                        {"id": "hours", "title": "Horario da loja"},
                    ],
                },
                "branches": {"pickup": "pickup_order", "catalog": "catalog_hub", "hours": "hours_info"},
                "next": "menu_more",
            },
            {
                "id": "menu_more",
                "type": "send_buttons",
                "config": {
                    "text": "Ou, se preferir:",
                    "buttons": [
                        {"id": "human", "title": "Falar com atendente"},
                        {"id": "end", "title": "Encerrar"},
                    ],
                },
                "branches": {"human": "handoff", "end": "bye"},
            },
            {
                "id": "pickup_order",
                "type": "ask_question",
                "config": {"text": "Claro! Me passa o numero do pedido, por favor.", "variable": "order_number"},
                "next": "pickup_time",
            },
            {
                "id": "pickup_time",
                "type": "ask_question",
                "config": {"text": "Perfeito! Qual dia/horario voce prefere retirar?", "variable": "pickup_day_time"},
                "next": "pickup_confirm",
            },
            {
                "id": "pickup_confirm",
                "type": "send_message",
                "config": {"text": "Que bom! Pedido {{order_number}} separado para retirada em {{pickup_day_time}} ✅"},
                "next": "share_address",
            },
            {
                "id": "catalog_hub",
                "type": "send_buttons",
                "config": {
                    "text": "Perfeito! O que voce quer ver agora?",
                    "buttons": [
                        {"id": "categories", "title": "Ver categorias"},
                        {"id": "promotions", "title": "Ver promocoes"},
                        {"id": "payment", "title": "Metodo de pagamento"},
                    ],
                },
                "branches": {
                    "categories": "news_categories",
                    "promotions": "promo_categories",
                    "payment": "payment_methods",
                },
            },
            {
                "id": "news_categories",
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "catalog_category",
                    "page_size": 8,
                    "show_only_active": True,
                },
                "next": "news_products",
            },
            {
                "id": "news_products",
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category_from": "catalog_category",
                    "variable": "catalog_product_id",
                    "page_size": 8,
                    "show_only_active": True,
                },
                "next": "news_product_detail",
            },
            {
                "id": "news_product_detail",
                "type": "send_catalog",
                "config": {
                    "view": "product_detail",
                    "product_from": "catalog_product_id",
                    "show_only_active": True,
                },
                "next": "continue_menu",
            },
            {
                "id": "promo_categories",
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "promo_category",
                    "page_size": 8,
                    "show_only_active": True,
                    "promotions_only": True,
                },
                "next": "promo_products",
            },
            {
                "id": "promo_products",
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category_from": "promo_category",
                    "variable": "promo_product_id",
                    "page_size": 8,
                    "show_only_active": True,
                    "promotions_only": True,
                },
                "next": "promo_product_detail",
            },
            {
                "id": "promo_product_detail",
                "type": "send_catalog",
                "config": {
                    "view": "product_detail",
                    "product_from": "promo_product_id",
                    "show_only_active": True,
                    "promotions_only": True,
                },
                "next": "continue_menu",
            },
            {
                "id": "payment_methods",
                "type": "send_message",
                "config": {
                    "text": ("Temos essas formas de pagamento:\n• PIX\n• Cartao de credito\n• Cartao de debito"),
                },
                "next": "continue_menu",
            },
            {
                "id": "hours_info",
                "type": "send_message",
                "config": {"text": "Nosso horario e de segunda a sabado, das 9h as 19h 🕘"},
                "next": "continue_menu",
            },
            {
                "id": "share_address",
                "type": "send_message",
                "config": {"text": "Nosso endereco: Rua Exemplo, 123 - Centro, Salvador/BA 📍"},
                "next": "continue_menu",
            },
            {
                "id": "continue_menu",
                "type": "send_buttons",
                "config": {
                    "text": "Posso te ajudar com mais alguma coisa?",
                    "buttons": [
                        {"id": "again", "title": "Sim, continuar"},
                        {"id": "human", "title": "Falar com atendente"},
                        {"id": "finish", "title": "Encerrar"},
                    ],
                },
                "branches": {"again": "menu_main", "human": "handoff", "finish": "bye"},
            },
            {
                "id": "handoff",
                "type": "handoff",
                "config": {"text": "Claro! Vou te conectar com um atendente agora 😊"},
            },
            {
                "id": "bye",
                "type": "end",
                "config": {"text": "Perfeito! Quando quiser, e so me chamar por aqui 😊"},
            },
        ],
    },
    {
        "name": "Retirada Rapida",
        "description": "Fluxo rapido para retirada de pedido online",
        "trigger_keywords": ["retirar", "retirada", "buscar pedido", "pedido pronto"],
        "status": "active",
        "steps": [
            {
                "id": "intro",
                "type": "send_message",
                "config": {"text": "Claro! Vamos agilizar sua retirada 🙂"},
                "next": "ask_order",
            },
            {
                "id": "ask_order",
                "type": "ask_question",
                "config": {"text": "Me passa o numero do pedido, por favor.", "variable": "order_number"},
                "next": "ask_time",
            },
            {
                "id": "ask_time",
                "type": "ask_question",
                "config": {"text": "Qual horario voce prefere retirar?", "variable": "pickup_day_time"},
                "next": "confirm",
            },
            {
                "id": "confirm",
                "type": "send_message",
                "config": {"text": "Perfeito! Pedido {{order_number}} separado para {{pickup_day_time}}."},
                "next": "address",
            },
            {
                "id": "address",
                "type": "send_message",
                "config": {"text": "Endereco: Rua Exemplo, 123 - Centro, Salvador/BA 📍"},
                "next": "final_menu",
            },
            {
                "id": "final_menu",
                "type": "send_buttons",
                "config": {
                    "text": "Quer mais alguma ajuda?",
                    "buttons": [
                        {"id": "human", "title": "Falar com atendente"},
                        {"id": "end", "title": "Nao, obrigado"},
                    ],
                },
                "branches": {"human": "handoff", "end": "bye"},
            },
            {
                "id": "handoff",
                "type": "handoff",
                "config": {"text": "Claro! Vou te conectar com um atendente agora 😊"},
            },
            {
                "id": "bye",
                "type": "end",
                "config": {"text": "Perfeito! Qualquer coisa, e so chamar."},
            },
        ],
    },
    {
        "name": "Fluxo Contato",
        "description": "Coleta contato (nome, telefone, email e interesse) e salva lead.",
        "trigger_keywords": ["contato", "cadastrar contato", "quero catalogo", "quero novidades", "me chama"],
        "status": "active",
        "steps": [
            {
                "id": "intro",
                "type": "send_message",
                "config": {"text": "Perfeito! Vou anotar seus dados rapidinho 😊"},
                "next": "ask_name",
            },
            {
                "id": "ask_name",
                "type": "ask_question",
                "config": {"text": "Qual e o seu nome?", "variable": "name"},
                "next": "ask_phone",
            },
            {
                "id": "ask_phone",
                "type": "ask_question",
                "config": {"text": "Qual seu telefone com DDD?", "variable": "phone"},
                "next": "ask_email",
            },
            {
                "id": "ask_email",
                "type": "ask_question",
                "config": {"text": "Se quiser, me passa seu melhor e-mail.", "variable": "email"},
                "next": "ask_interest",
            },
            {
                "id": "ask_interest",
                "type": "ask_question",
                "config": {"text": "Voce procura qual tipo de roupa hoje?", "variable": "interest"},
                "next": "save_lead",
            },
            {
                "id": "save_lead",
                "type": "capture_lead",
                "config": {"name_var": "name", "phone_var": "phone", "email_var": "email"},
                "next": "confirm",
            },
            {
                "id": "confirm",
                "type": "send_message",
                "config": {"text": "Pronto, {{name}}! Contato salvo ✅"},
                "next": "final_menu",
            },
            {
                "id": "final_menu",
                "type": "send_buttons",
                "config": {
                    "text": "Quer continuar?",
                    "buttons": [
                        {"id": "catalog", "title": "Ver catalogo"},
                        {"id": "human", "title": "Falar com atendente"},
                        {"id": "finish", "title": "Encerrar"},
                    ],
                },
                "branches": {"catalog": "catalog_hub", "human": "handoff", "finish": "bye"},
            },
            {
                "id": "catalog_hub",
                "type": "send_buttons",
                "config": {
                    "text": "Boa! O que voce quer ver no catalogo?",
                    "buttons": [
                        {"id": "categories", "title": "Ver categorias"},
                        {"id": "promotions", "title": "Ver promocoes"},
                        {"id": "payment", "title": "Metodo de pagamento"},
                    ],
                },
                "branches": {
                    "categories": "news_categories",
                    "promotions": "promo_categories",
                    "payment": "payment_methods",
                },
            },
            {
                "id": "news_categories",
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "catalog_category",
                    "page_size": 8,
                    "show_only_active": True,
                },
                "next": "news_products",
            },
            {
                "id": "news_products",
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category_from": "catalog_category",
                    "variable": "catalog_product_id",
                    "page_size": 8,
                    "show_only_active": True,
                },
                "next": "news_detail",
            },
            {
                "id": "news_detail",
                "type": "send_catalog",
                "config": {
                    "view": "product_detail",
                    "product_from": "catalog_product_id",
                    "show_only_active": True,
                },
                "next": "bye",
            },
            {
                "id": "promo_categories",
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "promo_category",
                    "page_size": 8,
                    "show_only_active": True,
                    "promotions_only": True,
                },
                "next": "promo_products",
            },
            {
                "id": "promo_products",
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category_from": "promo_category",
                    "variable": "promo_product_id",
                    "page_size": 8,
                    "show_only_active": True,
                    "promotions_only": True,
                },
                "next": "promo_detail",
            },
            {
                "id": "promo_detail",
                "type": "send_catalog",
                "config": {
                    "view": "product_detail",
                    "product_from": "promo_product_id",
                    "show_only_active": True,
                    "promotions_only": True,
                },
                "next": "bye",
            },
            {
                "id": "payment_methods",
                "type": "send_message",
                "config": {"text": "Pagamento por PIX, cartao de credito e cartao de debito 💳"},
                "next": "bye",
            },
            {
                "id": "handoff",
                "type": "handoff",
                "config": {"text": "Claro! Vou te conectar com um atendente agora 😊"},
            },
            {
                "id": "bye",
                "type": "end",
                "config": {"text": "Perfeito! Quando quiser, e so me chamar por aqui 😊"},
            },
        ],
    },
    {
        "name": "Fluxo Agendamento",
        "description": "Coleta dados e cria agendamento automaticamente.",
        "trigger_keywords": ["agendar", "agendamento", "marcar horario", "marcar visita"],
        "status": "active",
        "steps": [
            {
                "id": "intro",
                "type": "send_message",
                "config": {"text": "Perfeito! Vamos marcar isso rapidinho 📅"},
                "next": "ask_name",
            },
            {
                "id": "ask_name",
                "type": "ask_question",
                "config": {"text": "Qual e o seu nome?", "variable": "name"},
                "next": "ask_service",
            },
            {
                "id": "ask_service",
                "type": "ask_question",
                "config": {"text": "Voce quer agendar para qual servico?", "variable": "service"},
                "next": "ask_date",
            },
            {
                "id": "ask_date",
                "type": "ask_question",
                "config": {
                    "text": "Qual data voce prefere? (ex: 10/03 ou 2026-03-10)",
                    "variable": "date",
                    "validation": {
                        "regex": "\\b(\\d{1,2}/\\d{1,2}(?:/\\d{2,4})?|\\d{4}-\\d{2}-\\d{2}|hoje|amanha|amanhã)\\b",
                        "error_message": "Me diz so a data, por favor 🙂 Ex: 10/03",
                    },
                },
                "next": "ask_time",
            },
            {
                "id": "ask_time",
                "type": "ask_question",
                "config": {
                    "text": "E qual horario fica melhor pra voce? (ex: 16h ou 16:00)",
                    "variable": "time",
                    "validation": {
                        "regex": "\\b([01]?\\d|2[0-3])(?::[0-5]\\d)?\\s*h?\\b",
                        "error_message": "Me diz so o horario 🙂 Ex: 16h",
                    },
                },
                "next": "save_schedule",
            },
            {
                "id": "save_schedule",
                "type": "schedule",
                "config": {
                    "name_var": "name",
                    "date_var": "date",
                    "time_var": "time",
                    "service_var": "service",
                },
                "next": "confirm",
            },
            {
                "id": "confirm",
                "type": "send_message",
                "config": {"text": "Agendado, {{name}}! Te espero em {{date}} as {{time}} ✅"},
                "next": "final_menu",
            },
            {
                "id": "final_menu",
                "type": "send_buttons",
                "config": {
                    "text": "Quer mais alguma coisa?",
                    "buttons": [
                        {"id": "human", "title": "Falar com atendente"},
                        {"id": "finish", "title": "Encerrar"},
                    ],
                },
                "branches": {"human": "handoff", "finish": "bye"},
            },
            {
                "id": "handoff",
                "type": "handoff",
                "config": {"text": "Claro! Vou te conectar com um atendente agora 😊"},
            },
            {
                "id": "bye",
                "type": "end",
                "config": {"text": "Perfeito! Qualquer coisa, e so chamar."},
            },
        ],
    },
    {
        "name": "Fluxo Cupom",
        "description": "Qualifica intencao e envia automaticamente o cupom ativo mais recente.",
        "trigger_keywords": ["cupom", "desconto", "promocao", "promoção", "oferta"],
        "status": "active",
        "steps": [
            {
                "id": "qualify",
                "type": "send_buttons",
                "config": {
                    "text": "Que bom! Me fala o que voce quer agora:",
                    "buttons": [
                        {"id": "buy_now", "title": "Comprar hoje"},
                        {"id": "catalog", "title": "Ver catalogo"},
                        {"id": "human", "title": "Falar com atendente"},
                    ],
                },
                "branches": {"buy_now": "send_coupon", "catalog": "catalog_hub", "human": "handoff"},
            },
            {
                "id": "send_coupon",
                "type": "send_coupon",
                "config": {},
                "next": "coupon_confirm",
            },
            {
                "id": "coupon_confirm",
                "type": "send_message",
                "config": {"text": "Perfeito! Se quiser, te ajudo a fechar o pedido agora 😉"},
                "next": "final_menu",
            },
            {
                "id": "catalog_hub",
                "type": "send_buttons",
                "config": {
                    "text": "Perfeito! Como quer navegar no catalogo?",
                    "buttons": [
                        {"id": "categories", "title": "Ver categorias"},
                        {"id": "promotions", "title": "Ver promocoes"},
                        {"id": "payment", "title": "Metodo de pagamento"},
                    ],
                },
                "branches": {
                    "categories": "news_categories",
                    "promotions": "promo_categories",
                    "payment": "payment_methods",
                },
            },
            {
                "id": "news_categories",
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "catalog_category",
                    "page_size": 8,
                    "show_only_active": True,
                },
                "next": "news_products",
            },
            {
                "id": "news_products",
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category_from": "catalog_category",
                    "variable": "catalog_product_id",
                    "page_size": 8,
                    "show_only_active": True,
                },
                "next": "news_detail",
            },
            {
                "id": "news_detail",
                "type": "send_catalog",
                "config": {
                    "view": "product_detail",
                    "product_from": "catalog_product_id",
                    "show_only_active": True,
                },
                "next": "final_menu",
            },
            {
                "id": "promo_categories",
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "promo_category",
                    "page_size": 8,
                    "show_only_active": True,
                    "promotions_only": True,
                },
                "next": "promo_products",
            },
            {
                "id": "promo_products",
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category_from": "promo_category",
                    "variable": "promo_product_id",
                    "page_size": 8,
                    "show_only_active": True,
                    "promotions_only": True,
                },
                "next": "promo_detail",
            },
            {
                "id": "promo_detail",
                "type": "send_catalog",
                "config": {
                    "view": "product_detail",
                    "product_from": "promo_product_id",
                    "show_only_active": True,
                    "promotions_only": True,
                },
                "next": "final_menu",
            },
            {
                "id": "payment_methods",
                "type": "send_message",
                "config": {"text": "Pagamento por PIX, cartao de credito e cartao de debito 💳"},
                "next": "final_menu",
            },
            {
                "id": "final_menu",
                "type": "send_buttons",
                "config": {
                    "text": "Como voce prefere continuar?",
                    "buttons": [
                        {"id": "human", "title": "Falar com atendente"},
                        {"id": "finish", "title": "Encerrar"},
                    ],
                },
                "branches": {"human": "handoff", "finish": "bye"},
            },
            {
                "id": "handoff",
                "type": "handoff",
                "config": {"text": "Claro! Vou te conectar com um atendente agora 😊"},
            },
            {
                "id": "bye",
                "type": "end",
                "config": {"text": "Fechado! Quando quiser, e so me chamar 😊"},
            },
        ],
    },
]

CLOTHING_STORE_PRODUCTS: list[dict] = [
    {
        "name": "Conjunto Lara Off",
        "description": "Conjunto feminino em alfaiataria leve.",
        "price": "319.90",
        "category": "conjunto",
        "is_active": True,
        "external_ref": "hse7e_conjunto_lara_off",
    },
    {
        "name": "Blusa Lua",
        "description": "Blusa versátil para looks casuais.",
        "price": "99.90",
        "category": "blusa",
        "is_active": True,
        "external_ref": "hse7e_blusa_lua",
    },
    {
        "name": "Blusa Melissa",
        "description": "Blusa feminina com caimento confortável.",
        "price": "99.90",
        "category": "blusa",
        "is_active": True,
        "external_ref": "hse7e_blusa_melissa",
    },
    {
        "name": "Blusa Victoria",
        "description": "Modelo elegante para dia e noite.",
        "price": "149.90",
        "category": "blusa",
        "is_active": True,
        "external_ref": "hse7e_blusa_victoria",
    },
    {
        "name": "Short Gabi",
        "description": "Short leve com modelagem moderna.",
        "price": "169.90",
        "category": "short",
        "is_active": True,
        "external_ref": "hse7e_short_gabi",
    },
    {
        "name": "Macaquinho Lais",
        "description": "Macaquinho feminino para looks rápidos e estilosos.",
        "price": "159.90",
        "category": "macaquinho",
        "is_active": True,
        "external_ref": "hse7e_macaquinho_lais",
    },
    {
        "name": "Vestido Livia",
        "description": "Vestido feminino para ocasiões especiais.",
        "price": "319.90",
        "category": "vestido",
        "is_active": True,
        "external_ref": "hse7e_vestido_livia",
    },
    {
        "name": "Kimono Giovana",
        "description": "Kimono leve para composição de look.",
        "price": "259.90",
        "category": "kimono",
        "is_active": True,
        "external_ref": "hse7e_kimono_giovana",
    },
]


NICHE_REGISTRY: dict[str, dict] = {
    "clothing_store": {
        "label": "Loja de Roupas",
        "templates": CLOTHING_STORE_TEMPLATES,
        "flows": CLOTHING_STORE_FLOWS,
        "products": CLOTHING_STORE_PRODUCTS,
        "global_fallback": {
            "text": (
                "Nao tenho certeza se entendi 😅\n\n"
                "Voce quer:\n1️⃣ visitar a loja\n2️⃣ retirar um pedido\n"
                "3️⃣ ver catalogo\n4️⃣ falar com um atendente"
            ),
        },
        "timeouts": {
            "after_15_minutes": {
                "text": "Oi {{name}}! So passando para ver se ainda posso te ajudar com algo 😊",
            },
            "after_24_hours": {
                "text": "Vou encerrar nossa conversa por enquanto, mas quando quiser e so me chamar!",
            },
        },
        "analytics": {
            "events": [
                "flow_started",
                "state_viewed",
                "entity_collected",
                "menu_option_selected",
                "conversion_completed",
                "handoff_requested",
                "timeout_15m",
                "timeout_24h",
            ],
            "funnel": [
                "start",
                "ask_name",
                "menu_main",
                "intent_branch",
                "address_shared",
                "end_or_handoff",
            ],
        },
    },
}
