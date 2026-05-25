from __future__ import annotations

import uuid

import pytest

from app.domain.models import (
    AutomationFlow,
    CatalogItem,
    Channel,
    Conversation,
    FlowStatus,
)
from app.domain.models import Session as ConversationSession
from app.integrations.whatsapp_client import SendResult
from app.services.flow_engine import FlowEngine


class CatalogSender:
    def __init__(self) -> None:
        self.texts: list[str] = []
        self.lists: list[dict] = []
        self.media: list[dict] = []

    async def send_text(self, *, company_id: str, contact_id: str, text: str, reply_to_message_id=None):
        self.texts.append(text)
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")

    async def send_buttons(self, **kwargs):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")

    async def send_list(self, **kwargs):
        self.lists.append(kwargs)
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")

    async def send_media(self, **kwargs):
        self.media.append(kwargs)
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")


class TextOnlySender:
    def __init__(self) -> None:
        self.texts: list[str] = []

    async def send_text(self, *, company_id: str, contact_id: str, text: str, reply_to_message_id=None):
        self.texts.append(text)
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")

    async def send_buttons(self, **kwargs):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")

    async def send_list(self, **kwargs):
        return SendResult(provider_message_id=str(uuid.uuid4()), status="sent")


@pytest.mark.asyncio
async def test_send_catalog_guided_navigation_with_media(db_session):
    company_id = "acme"
    contact_id = "5511999999999"

    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id=contact_id,
    )
    db_session.add(conversation)
    db_session.flush()

    session = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={},
    )
    db_session.add(session)

    camisa = CatalogItem(
        company_id=company_id,
        name="Camisa Naturale",
        description="Camisa de botao",
        price="189.90",
        image_url="https://images.tcdn.com.br/camisa.jpg",
        category="Camisas",
        is_active=True,
    )
    short = CatalogItem(
        company_id=company_id,
        name="Short Riviera",
        description="Short casual",
        price="199.90",
        image_url="https://images.tcdn.com.br/short.jpg",
        category="Shorts",
        is_active=True,
    )
    db_session.add_all([camisa, short])
    db_session.flush()

    flow = AutomationFlow(
        company_id=company_id,
        name="Catalogo Guiado",
        description="Categoria -> produto -> detalhe",
        trigger_keywords=["catalogo"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "catalog_category",
                    "page_size": 8,
                },
                "next_step": 1,
            },
            {
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category_from": "catalog_category",
                    "variable": "catalog_product_id",
                    "page_size": 8,
                },
                "next_step": 2,
            },
            {
                "type": "send_catalog",
                "config": {
                    "view": "product_detail",
                    "product_from": "catalog_product_id",
                },
                "next_step": 3,
            },
            {
                "type": "handoff",
                "config": {"text": "Conectando atendente..."},
            },
        ],
    )
    db_session.add(flow)
    db_session.commit()

    sender = CatalogSender()
    engine = FlowEngine(
        db=db_session,
        sender=sender,
        company_id=company_id,
        channel=Channel.WHATSAPP,
        contact_id=contact_id,
        conversation_id=conversation.id,
    )

    started = await engine.start_flow(session=session, flow_id=flow.id)
    assert started is True
    assert session.state.get("current_step") == 0
    assert session.state.get("waiting_for") == "user_reply"
    assert len(sender.lists) == 1

    first_rows = sender.lists[0]["sections"][0]["rows"]
    assert any(row["title"] == "Camisas" for row in first_rows)

    handled_category = await engine.handle_inbound(
        session=session,
        inbound_text="Camisas",
        raw_payload={},
    )
    assert handled_category is True
    assert session.state.get("current_step") == 1
    assert session.state.get("waiting_for") == "user_reply"
    assert len(sender.lists) == 2

    product_choice = sender.lists[1]["sections"][0]["rows"][0]["title"]
    handled_product = await engine.handle_inbound(
        session=session,
        inbound_text=product_choice,
        raw_payload={},
    )
    assert handled_product is True

    assert "flow_id" not in (session.state or {})
    assert session.state.get("handoff_requested") is True
    assert len(sender.media) == 1
    assert sender.media[0]["media_type"] == "image"
    assert sender.media[0]["media_url"] == "https://images.tcdn.com.br/camisa.jpg"
    assert any("Conectando atendente" in text for text in sender.texts)


@pytest.mark.asyncio
async def test_send_catalog_product_detail_falls_back_to_text_when_no_media_sender(db_session):
    company_id = "acme"
    contact_id = "5511888888888"

    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id=contact_id,
    )
    db_session.add(conversation)
    db_session.flush()

    session = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={},
    )
    db_session.add(session)

    item = CatalogItem(
        company_id=company_id,
        name="Camisa Naturale",
        description="Camisa de botao",
        price="189.90",
        image_url="https://images.tcdn.com.br/camisa.jpg",
        category="Camisas",
        is_active=True,
    )
    db_session.add(item)
    db_session.flush()

    flow = AutomationFlow(
        company_id=company_id,
        name="Catalogo Detalhe",
        description="Detalhe sem media nativa",
        trigger_keywords=["detalhe"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "send_catalog",
                "config": {
                    "view": "product_detail",
                    "product_id": str(item.id),
                },
                "next_step": 1,
            },
            {
                "type": "handoff",
                "config": {"text": "Atendente em seguida"},
            },
        ],
    )
    db_session.add(flow)
    db_session.commit()

    sender = TextOnlySender()
    engine = FlowEngine(
        db=db_session,
        sender=sender,
        company_id=company_id,
        channel=Channel.WHATSAPP,
        contact_id=contact_id,
        conversation_id=conversation.id,
    )

    started = await engine.start_flow(session=session, flow_id=flow.id)
    assert started is True
    assert any("Foto: https://images.tcdn.com.br/camisa.jpg" in text for text in sender.texts)


@pytest.mark.asyncio
async def test_send_catalog_categories_are_grouped_as_macro_labels(db_session):
    company_id = "acme"
    contact_id = "5511777777777"

    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id=contact_id,
    )
    db_session.add(conversation)
    db_session.flush()

    session = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={},
    )
    db_session.add(session)

    db_session.add_all(
        [
            CatalogItem(
                company_id=company_id,
                name="Camisa Naturale",
                description="Camisa de botao",
                price="189.90",
                category="Camisa de Botão",
                is_active=True,
            ),
            CatalogItem(
                company_id=company_id,
                name="Polo Slim",
                description="Polo premium",
                price="169.90",
                category="Camisa Polo",
                is_active=True,
            ),
            CatalogItem(
                company_id=company_id,
                name="Short Riviera",
                description="Short casual",
                price="199.90",
                category="Shorts Linho",
                is_active=True,
            ),
        ]
    )
    db_session.flush()

    flow = AutomationFlow(
        company_id=company_id,
        name="Catalogo Macro",
        description="Agrupa categorias",
        trigger_keywords=["catalogo"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "catalog_category",
                },
                "next_step": 1,
            },
            {
                "type": "handoff",
                "config": {"text": "Conectando atendente..."},
            },
        ],
    )
    db_session.add(flow)
    db_session.commit()

    sender = CatalogSender()
    engine = FlowEngine(
        db=db_session,
        sender=sender,
        company_id=company_id,
        channel=Channel.WHATSAPP,
        contact_id=contact_id,
        conversation_id=conversation.id,
    )

    started = await engine.start_flow(session=session, flow_id=flow.id)
    assert started is True
    assert len(sender.lists) == 1

    rows = sender.lists[0]["sections"][0]["rows"]
    titles = {row["title"] for row in rows}
    assert "Camisas" in titles
    assert "Shorts" in titles
    assert "Camisa de Botão" not in titles


@pytest.mark.asyncio
async def test_send_catalog_products_disambiguates_long_similar_names(db_session):
    company_id = "acme"
    contact_id = "5511666666666"

    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id=contact_id,
    )
    db_session.add(conversation)
    db_session.flush()

    session = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={},
    )
    db_session.add(session)

    db_session.add_all(
        [
            CatalogItem(
                company_id=company_id,
                name="Sandália Papete Siena Camurça - Castanho",
                description="Modelo 1",
                price="189.90",
                category="Calçados",
                is_active=True,
            ),
            CatalogItem(
                company_id=company_id,
                name="Sandália Papete Siena Camurça - OFF",
                description="Modelo 2",
                price="189.90",
                category="Calçados",
                is_active=True,
            ),
            CatalogItem(
                company_id=company_id,
                name="Sandália Papete Siena Camurça - Preto",
                description="Modelo 3",
                price="189.90",
                category="Calçados",
                is_active=True,
            ),
        ]
    )
    db_session.flush()

    flow = AutomationFlow(
        company_id=company_id,
        name="Catalogo Produtos Unicos",
        description="Garante títulos distintos em nomes longos",
        trigger_keywords=["calcados"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category": "Calçados",
                    "variable": "catalog_product_id",
                    "page_size": 8,
                },
                "next_step": 1,
            },
            {
                "type": "handoff",
                "config": {"text": "Conectando atendente..."},
            },
        ],
    )
    db_session.add(flow)
    db_session.commit()

    sender = CatalogSender()
    engine = FlowEngine(
        db=db_session,
        sender=sender,
        company_id=company_id,
        channel=Channel.WHATSAPP,
        contact_id=contact_id,
        conversation_id=conversation.id,
    )

    started = await engine.start_flow(session=session, flow_id=flow.id)
    assert started is True
    assert len(sender.lists) == 1

    rows = sender.lists[0]["sections"][0]["rows"]
    titles = [row["title"] for row in rows if not str(row.get("id", "")).startswith("__")]
    assert len(titles) == 3
    assert len(set(titles)) == 3


@pytest.mark.asyncio
async def test_send_catalog_promotions_only_filters_by_sale_or_off_rules(db_session):
    company_id = "acme"
    contact_id = "5511666666666"

    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id=contact_id,
    )
    db_session.add(conversation)
    db_session.flush()

    session = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={},
    )
    db_session.add(session)

    db_session.add_all(
        [
            CatalogItem(
                company_id=company_id,
                name="Camisa OFF Verde",
                description="promo por nome",
                price="129.90",
                image_url="https://images.tcdn.com.br/camisa-off.jpg",
                category="Camisas",
                is_active=True,
                metadata_json={"product_url": "https://www.hse7e.com.br/camisa-off-verde"},
            ),
            CatalogItem(
                company_id=company_id,
                name="Bermuda Riviera",
                description="promo por categoria",
                price="149.90",
                image_url="https://images.tcdn.com.br/bermuda-sale.jpg",
                category="Sale",
                is_active=True,
                metadata_json={"product_url": "https://www.hse7e.com.br/short-riviera"},
            ),
            CatalogItem(
                company_id=company_id,
                name="Polo Slim Fit",
                description="promo por slug",
                price="169.90",
                image_url="https://images.tcdn.com.br/polo-sale.jpg",
                category="Camisas",
                is_active=True,
                metadata_json={"product_url": "https://www.hse7e.com.br/sale/polo-slim-fit"},
            ),
            CatalogItem(
                company_id=company_id,
                name="Camiseta Básica",
                description="não promocional",
                price="89.90",
                image_url="https://images.tcdn.com.br/camiseta.jpg",
                category="Camisetas",
                is_active=True,
                metadata_json={"product_url": "https://www.hse7e.com.br/camiseta-basica"},
            ),
        ]
    )
    db_session.flush()

    flow = AutomationFlow(
        company_id=company_id,
        name="Promoções Guiadas",
        description="Filtro promotions_only",
        trigger_keywords=["promocoes"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "promo_category",
                    "promotions_only": True,
                    "show_only_active": True,
                },
                "next_step": 1,
            },
            {
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category_from": "promo_category",
                    "variable": "promo_product_id",
                    "promotions_only": True,
                    "show_only_active": True,
                },
                "next_step": 2,
            },
            {
                "type": "send_catalog",
                "config": {
                    "view": "product_detail",
                    "product_from": "promo_product_id",
                    "promotions_only": True,
                    "show_only_active": True,
                },
                "next_step": 3,
            },
            {"type": "handoff", "config": {"text": "Conectando atendente..."}},
        ],
    )
    db_session.add(flow)
    db_session.commit()

    sender = CatalogSender()
    engine = FlowEngine(
        db=db_session,
        sender=sender,
        company_id=company_id,
        channel=Channel.WHATSAPP,
        contact_id=contact_id,
        conversation_id=conversation.id,
    )

    started = await engine.start_flow(session=session, flow_id=flow.id)
    assert started is True
    first_rows = sender.lists[0]["sections"][0]["rows"]
    first_titles = {row["title"] for row in first_rows}
    # Camisas appears because it has promotional items; Camisetas should be filtered out.
    assert "Camisas" in first_titles
    assert "Promoção" in first_titles
    assert "Camisetas" not in first_titles

    handled_category = await engine.handle_inbound(
        session=session,
        inbound_text="Camisas",
        raw_payload={},
    )
    assert handled_category is True
    second_rows = sender.lists[1]["sections"][0]["rows"]
    second_titles = {row["title"] for row in second_rows}
    assert "Camisa OFF Verde" in second_titles
    assert "Polo Slim Fit" in second_titles
    assert "Camiseta Básica" not in second_titles


@pytest.mark.asyncio
async def test_send_catalog_accepts_oi_to_restart_menu_when_waiting_selection(db_session):
    company_id = "acme"
    contact_id = "5511555555555"

    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id=contact_id,
    )
    db_session.add(conversation)
    db_session.flush()

    session = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={},
    )
    db_session.add(session)

    db_session.add_all(
        [
            CatalogItem(
                company_id=company_id,
                name="Camisa Naturale",
                description="Camisa",
                price="189.90",
                category="Camisas",
                is_active=True,
            ),
            CatalogItem(
                company_id=company_id,
                name="Short Riviera",
                description="Short",
                price="199.90",
                category="Shorts",
                is_active=True,
            ),
        ]
    )
    db_session.flush()

    flow = AutomationFlow(
        company_id=company_id,
        name="Catalogo Reinicio",
        description="Permite reiniciar com oi",
        trigger_keywords=["catalogo"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "catalog_category",
                },
                "next_step": 1,
            },
            {"type": "handoff", "config": {"text": "Conectando atendente..."}},
        ],
    )
    db_session.add(flow)
    db_session.commit()

    sender = CatalogSender()
    engine = FlowEngine(
        db=db_session,
        sender=sender,
        company_id=company_id,
        channel=Channel.WHATSAPP,
        contact_id=contact_id,
        conversation_id=conversation.id,
    )

    started = await engine.start_flow(session=session, flow_id=flow.id)
    assert started is True
    assert session.state.get("current_step") == 0
    assert session.state.get("waiting_for") == "user_reply"
    assert len(sender.lists) == 1

    handled = await engine.handle_inbound(
        session=session,
        inbound_text="oi",
        raw_payload={},
    )
    assert handled is True
    assert session.state.get("current_step") == 0
    assert session.state.get("waiting_for") == "user_reply"
    assert len(sender.lists) == 2


@pytest.mark.asyncio
async def test_send_catalog_invalid_then_valid_option_keeps_context_without_global_fallback(db_session):
    company_id = "acme"
    contact_id = "5511444444444"

    conversation = Conversation(
        company_id=company_id,
        channel=Channel.WHATSAPP,
        external_contact_id=contact_id,
    )
    db_session.add(conversation)
    db_session.flush()

    session = ConversationSession(
        company_id=company_id,
        conversation_id=conversation.id,
        channel=Channel.WHATSAPP,
        state={},
    )
    db_session.add(session)

    products = [
        CatalogItem(
            company_id=company_id,
            name=f"Calça Gabardine {color}",
            description=f"Cor {color}",
            price="189.90",
            image_url=f"https://images.tcdn.com.br/calca-{idx}.jpg",
            category="Calças",
            is_active=True,
        )
        for idx, color in enumerate(
            ["Azul Claro", "Turquesa", "Cinza", "Preta", "Areia"],
            start=1,
        )
    ]
    db_session.add_all(products)
    db_session.flush()

    flow = AutomationFlow(
        company_id=company_id,
        name="Catalogo Carol",
        description="Valida resposta inválida e mantém contexto",
        trigger_keywords=["catalogo"],
        status=FlowStatus.ACTIVE,
        steps=[
            {
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": "catalog_category",
                },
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
                "config": {
                    "view": "product_detail",
                    "product_from": "catalog_product_id",
                },
                "next_step": 3,
            },
            {"type": "handoff", "config": {"text": "Conectando atendente..."}},
        ],
    )
    db_session.add(flow)
    db_session.commit()

    sender = CatalogSender()
    engine = FlowEngine(
        db=db_session,
        sender=sender,
        company_id=company_id,
        channel=Channel.WHATSAPP,
        contact_id=contact_id,
        conversation_id=conversation.id,
    )

    started = await engine.start_flow(session=session, flow_id=flow.id)
    assert started is True

    handled_category = await engine.handle_inbound(
        session=session,
        inbound_text="Calças",
        raw_payload={},
    )
    assert handled_category is True
    assert session.state.get("current_step") == 1
    assert session.state.get("waiting_for") == "user_reply"

    handled_invalid = await engine.handle_inbound(
        session=session,
        inbound_text="6",
        raw_payload={},
    )
    assert handled_invalid is True
    assert session.state.get("current_step") == 1
    assert session.state.get("waiting_for") == "user_reply"
    assert any("Não entendi" in text for text in sender.texts)

    handled_valid = await engine.handle_inbound(
        session=session,
        inbound_text="4",
        raw_payload={},
    )
    assert handled_valid is True
    assert len(sender.media) == 1
    assert any("Conectando atendente" in text for text in sender.texts)
    assert not any("No momento não tenho uma resposta automática" in (text or "") for text in sender.texts)
