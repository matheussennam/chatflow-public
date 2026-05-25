from __future__ import annotations

from app.domain.models import CatalogItem
from app.services.catalog_h7_sync_service import H7CatalogSyncService


def test_decode_string_preserves_plain_utf8_and_decodes_escaped_sequences(db_session):
    service = H7CatalogSyncService(db_session)

    plain = "Bonés em tecido Premium, super confortável."
    escaped = "Bon\\u00e9s em tecido Premium, super confort\\u00e1vel."
    html_escaped = "Camisa&nbsp;de&nbsp;Bot\\u00e3o"

    assert service._decode_string(plain) == "Bonés em tecido Premium, super confortável."
    assert service._decode_string(escaped) == "Bonés em tecido Premium, super confortável."
    assert service._decode_string(html_escaped) == "Camisa de Botão"


def test_parse_product_page_prefers_real_image_over_placeholder(db_session, monkeypatch):
    service = H7CatalogSyncService(db_session)
    product_url = "https://www.hse7e.com.br/acessorios/bones/dad-hat-azul-marinho-413"
    html_text = """
        <meta
            property="og:image"
            content="https://images.tcdn.com.br/img/img_prod/1294883/1713544566_prancheta_4.png"
        />
        <meta property="og:description" content="Bon\\u00e9 bonito" />
        <link rel="canonical" href="https://www.hse7e.com.br/acessorios/bones/dad-hat-azul-marinho-413" />
        <script>
          dataLayer=[{
            "idProduct":"413",
            "nameProduct":"Dad Hat - AZUL MARINHO",
            "category":"Bon\\u00e9s",
            "priceSell":"99.90",
            "availability":"YES",
            "urlImage":"https:\\/\\/images.tcdn.com.br\\/img\\/img_prod\\/1294883\\/dad_hat_azul_marinho_413_1_3b963ffcda3c5cd327bbd8521b763a5f.jpg"
          }];
        </script>
    """
    monkeypatch.setattr(service, "_download_text", lambda url, warnings: html_text)

    parsed, reason = service._parse_product_page(url=product_url, only_active=True)
    assert reason is None
    assert parsed is not None
    assert parsed["name"] == "Dad Hat - AZUL MARINHO"
    assert parsed["image_url"] == (
        "https://images.tcdn.com.br/img/img_prod/1294883/"
        "dad_hat_azul_marinho_413_1_3b963ffcda3c5cd327bbd8521b763a5f.jpg"
    )
    assert parsed["product_url"] == product_url


def test_sync_h7_upsert_and_idempotency(db_session, monkeypatch):
    company_id = "acme"
    existing = CatalogItem(
        company_id=company_id,
        name="Camisa antiga",
        description="modelo antigo",
        price="199.90",
        image_url="https://cdn.old/item.jpg",
        category="Camisas",
        is_active=True,
        metadata_json={"external_ref": "671", "product_url": "https://old/item"},
    )
    db_session.add(existing)
    db_session.commit()

    service = H7CatalogSyncService(db_session)

    def fake_discover(*, warnings):
        return ["https://example.com/sitemap_1.xml"]

    def fake_extract(*, sitemap_url, warnings):
        assert sitemap_url.endswith("sitemap_1.xml")
        return ["url-1", "url-2", "url-3"]

    parsed = {
        "url-1": (
            {
                "name": "Camisa Naturale",
                "description": "Camisa de botao",
                "price": "189.90",
                "image_url": "https://images.tcdn.com.br/camisa.jpg",
                "category": "Camisa de Botao",
                "is_active": True,
                "external_ref": "671",
                "product_url": "https://www.hse7e.com.br/camisas/camisa-naturale",
            },
            None,
        ),
        "url-2": (
            {
                "name": "Short Linho Riviera",
                "description": "Short casual",
                "price": "199.90",
                "image_url": "https://images.tcdn.com.br/short.jpg",
                "category": "Shorts Linho",
                "is_active": True,
                "external_ref": "900",
                "product_url": "https://www.hse7e.com.br/shorts/short-riviera",
            },
            None,
        ),
        "url-3": (None, "Produto sem preço válido ignorado: url-3"),
    }

    def fake_parse(*, url, only_active):
        assert only_active is True
        return parsed[url]

    monkeypatch.setattr(service, "_discover_sitemaps", fake_discover)
    monkeypatch.setattr(service, "_extract_urls_from_sitemap", fake_extract)
    monkeypatch.setattr(service, "_parse_product_page", fake_parse)

    first = service.sync(company_id=company_id, upsert=True, only_active=True)
    assert first["scanned"] == 3
    assert first["created"] == 1
    assert first["updated"] == 1
    assert first["skipped"] == 1
    assert first["categories_count"] == 2
    assert first["products_count"] == 2
    assert first["promo_rule_used"] == "sale_or_off"
    assert first["promo_detected_count"] == 0

    db_session.expire_all()
    items = (
        db_session.query(CatalogItem)
        .filter(CatalogItem.company_id == company_id)
        .order_by(CatalogItem.name.asc())
        .all()
    )
    assert len(items) == 2
    assert any(item.name == "Camisa Naturale" for item in items)
    assert any(item.name == "Short Linho Riviera" for item in items)

    second = service.sync(company_id=company_id, upsert=True, only_active=True)
    assert second["created"] == 0
    assert second["updated"] == 0
    assert second["unchanged"] == 2
    assert second["skipped"] == 1
    assert second["promo_rule_used"] == "sale_or_off"


def test_sync_h7_respects_upsert_false(db_session, monkeypatch):
    company_id = "acme"
    existing = CatalogItem(
        company_id=company_id,
        name="Camisa Naturale",
        description="desc",
        price="189.90",
        category="Camisa de Botao",
        is_active=True,
        metadata_json={"external_ref": "671"},
    )
    db_session.add(existing)
    db_session.commit()

    service = H7CatalogSyncService(db_session)

    monkeypatch.setattr(service, "_discover_sitemaps", lambda *, warnings: ["https://example.com/sitemap_1.xml"])
    monkeypatch.setattr(service, "_extract_urls_from_sitemap", lambda *, sitemap_url, warnings: ["url-1"])
    monkeypatch.setattr(
        service,
        "_parse_product_page",
        lambda *, url, only_active: (
            {
                "name": "Camisa Naturale",
                "description": "desc nova",
                "price": "149.90",
                "image_url": "https://images.tcdn.com.br/new.jpg",
                "category": "Camisa de Botao",
                "is_active": True,
                "external_ref": "671",
                "product_url": "https://www.hse7e.com.br/camisas/camisa-naturale",
            },
            None,
        ),
    )

    result = service.sync(company_id=company_id, upsert=False, only_active=True)
    assert result["created"] == 0
    assert result["updated"] == 0
    assert result["skipped"] == 1

    db_session.refresh(existing)
    assert existing.price == "189.90"


def test_dedupe_prefers_real_image_over_placeholder(db_session):
    service = H7CatalogSyncService(db_session)
    products = [
        {
            "name": "Dad Hat - AZUL MARINHO",
            "description": "desc",
            "price": "99.90",
            "image_url": "https://images.tcdn.com.br/img/img_prod/1294883/1713544566_prancheta_4.png",
            "category": "Bonés",
            "is_active": True,
            "external_ref": "413",
            "product_url": "https://www.hse7e.com.br/acessorios/bones/dad-hat-azul-marinho-413",
        },
        {
            "name": "Dad Hat - AZUL MARINHO",
            "description": "desc",
            "price": "99.90",
            "image_url": (
                "https://images.tcdn.com.br/img/img_prod/1294883/"
                "dad_hat_azul_marinho_413_1_3b963ffcda3c5cd327bbd8521b763a5f.jpg"
            ),
            "category": "Bonés",
            "is_active": True,
            "external_ref": "413",
            "product_url": "https://www.hse7e.com.br/acessorios/bones/dad-hat-azul-marinho-413",
        },
    ]
    warnings: list[str] = []

    deduped = service._dedupe_products(products, warnings=warnings)
    assert len(deduped) == 1
    assert deduped[0]["image_url"].endswith(".jpg")
