from __future__ import annotations

import html
import re
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.orm import Session

from app.domain.models import CatalogItem

_SITEMAP_ROOT = "https://www.hse7e.com.br/sitemap.xml"
_EMPTY_PRICE_VALUES = {"", "-", "n/a", "na", "none", "null"}


class H7CatalogSyncService:
    """Sync H7 public catalog pages into local catalog_items via upsert."""

    def __init__(self, db: Session, *, timeout_seconds: int = 20, max_warnings: int = 120) -> None:
        self.db = db
        self.timeout_seconds = timeout_seconds
        self.max_warnings = max_warnings

    def sync(
        self,
        *,
        company_id: str,
        upsert: bool = True,
        only_active: bool = True,
        deactivate_missing: bool = True,
        commit: bool = True,
    ) -> dict[str, Any]:
        warnings: list[str] = []
        sitemap_urls = self._discover_sitemaps(warnings=warnings)
        raw_urls: list[str] = []
        for sitemap_url in sitemap_urls:
            raw_urls.extend(self._extract_urls_from_sitemap(sitemap_url=sitemap_url, warnings=warnings))

        # keep order + dedupe
        seen_urls: set[str] = set()
        urls: list[str] = []
        for raw_url in raw_urls:
            normalized = raw_url.strip()
            if not normalized or normalized in seen_urls:
                continue
            seen_urls.add(normalized)
            urls.append(normalized)

        parsed_products: list[dict[str, Any]] = []
        scanned = 0
        skipped = 0

        for product_url in urls:
            scanned += 1
            parsed, reason = self._parse_product_page(url=product_url, only_active=only_active)
            if not parsed:
                skipped += 1
                if reason:
                    self._push_warning(warnings, reason)
                continue
            parsed_products.append(parsed)

        deduped_products = self._dedupe_products(parsed_products, warnings=warnings)
        categories_count = len(
            {str(item.get("category") or "").strip() for item in deduped_products if item.get("category")}
        )
        products_count = len(deduped_products)
        promo_detected_count = sum(
            1
            for item in deduped_products
            if self._is_promotion_candidate(
                name=item.get("name"),
                category=item.get("category"),
                product_url=item.get("product_url"),
            )
        )

        existing_items = self.db.query(CatalogItem).filter(CatalogItem.company_id == company_id).all()
        by_external_ref: dict[str, CatalogItem] = {}
        by_key: dict[str, CatalogItem] = {}
        for item in existing_items:
            metadata_json = dict(item.metadata_json or {})
            external_ref = str(metadata_json.get("external_ref") or "").strip()
            if external_ref:
                by_external_ref[external_ref] = item
            by_key[self._identity_key(item.name, item.category)] = item

        created = 0
        updated = 0
        unchanged = 0
        deactivated = 0
        seen_external_refs: set[str] = set()
        seen_identity_keys: set[str] = set()

        for product in deduped_products:
            external_ref = str(product.get("external_ref") or "").strip()
            identity = self._identity_key(product["name"], product.get("category"))
            if external_ref:
                seen_external_refs.add(external_ref)
            seen_identity_keys.add(identity)
            target = by_external_ref.get(external_ref) if external_ref else None
            if target is None:
                target = by_key.get(identity)

            if target is None:
                new_item = CatalogItem(
                    company_id=company_id,
                    name=product["name"],
                    description=product.get("description"),
                    price=product["price"],
                    image_url=product.get("image_url"),
                    category=product.get("category"),
                    is_active=product.get("is_active", True),
                    metadata_json={
                        "external_ref": external_ref or None,
                        "product_url": product.get("product_url"),
                        "source": "h7_sitemap",
                    },
                )
                self.db.add(new_item)
                created += 1
                if external_ref:
                    by_external_ref[external_ref] = new_item
                by_key[identity] = new_item
                continue

            if not upsert:
                skipped += 1
                continue

            current_metadata = dict(target.metadata_json or {})
            incoming_is_active = product.get("is_active", True)
            incoming_name = product["name"]
            incoming_description = product.get("description")
            incoming_price = product["price"]
            incoming_image_url = product.get("image_url")
            incoming_category = product.get("category")
            incoming_product_url = product.get("product_url")
            needs_update = (
                target.name != incoming_name
                or target.description != incoming_description
                or target.price != incoming_price
                or target.image_url != incoming_image_url
                or target.category != incoming_category
                or target.is_active != incoming_is_active
                or str(current_metadata.get("product_url") or "") != str(incoming_product_url or "")
                or (external_ref and str(current_metadata.get("external_ref") or "") != external_ref)
            )
            if not needs_update:
                unchanged += 1
                continue

            target.name = incoming_name
            target.description = incoming_description
            target.price = incoming_price
            target.image_url = incoming_image_url
            target.category = incoming_category
            target.is_active = incoming_is_active
            metadata_json = dict(target.metadata_json or {})
            if external_ref:
                metadata_json["external_ref"] = external_ref
            metadata_json["product_url"] = incoming_product_url
            metadata_json["source"] = "h7_sitemap"
            target.metadata_json = metadata_json
            updated += 1

        if deactivate_missing:
            for item in existing_items:
                metadata_json = dict(item.metadata_json or {})
                source = str(metadata_json.get("source") or "").strip().lower()
                item_external_ref = str(metadata_json.get("external_ref") or "").strip()
                if source != "h7_sitemap" and not item_external_ref:
                    continue
                item_identity = self._identity_key(item.name, item.category)
                is_present = (
                    item_external_ref in seen_external_refs
                    if item_external_ref
                    else item_identity in seen_identity_keys
                )
                if not is_present and item.is_active:
                    item.is_active = False
                    deactivated += 1

        if commit:
            self.db.commit()

        return {
            "scanned": scanned,
            "created": created,
            "updated": updated,
            "deactivated": deactivated,
            "unchanged": unchanged,
            "skipped": skipped,
            "warnings": warnings,
            "categories_count": categories_count,
            "products_count": products_count,
            "promo_detected_count": promo_detected_count,
            "promo_rule_used": "sale_or_off",
        }

    def _discover_sitemaps(self, *, warnings: list[str]) -> list[str]:
        queue: list[str] = [_SITEMAP_ROOT]
        visited: set[str] = set()
        leaf_sitemaps: list[str] = []

        while queue:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)

            xml = self._download_text(current, warnings=warnings)
            if not xml:
                continue

            locs = [loc for loc in self._extract_locs(xml) if loc]
            if "<sitemapindex" in xml.lower() and locs:
                for loc in locs:
                    normalized = str(loc).strip()
                    if normalized and normalized not in visited:
                        queue.append(normalized)
                continue

            leaf_sitemaps.append(current)

        if leaf_sitemaps:
            return leaf_sitemaps
        return [_SITEMAP_ROOT]

    def _extract_urls_from_sitemap(self, *, sitemap_url: str, warnings: list[str]) -> list[str]:
        xml = self._download_text(sitemap_url, warnings=warnings)
        if not xml:
            return []
        return self._extract_locs(xml)

    @staticmethod
    def _extract_locs(xml_text: str) -> list[str]:
        return re.findall(r"<loc>([^<]+)</loc>", xml_text, flags=re.IGNORECASE)

    def _download_text(self, url: str, *, warnings: list[str]) -> str:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in {"http", "https"}:
            self._push_warning(warnings, f"URL ignorada por esquema inválido: {url}")
            return ""
        try:
            request = urllib.request.Request(  # noqa: S310 - scheme validated above
                url=url,
                headers={"User-Agent": ("Mozilla/5.0 (compatible; ChatflowBot/1.0; +https://www.hse7e.com.br)")},
            )
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:  # noqa: S310
                payload = response.read()
                charset = response.headers.get_content_charset() or "utf-8"
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            self._push_warning(warnings, f"Falha ao baixar {url}: {exc}")
            return ""

        decoded = payload.decode(charset, errors="ignore")
        if "\ufffd" in decoded and charset.lower() != "iso-8859-1":
            decoded = payload.decode("iso-8859-1", errors="ignore")
        return decoded

    def _parse_product_page(self, *, url: str, only_active: bool) -> tuple[dict[str, Any] | None, str | None]:
        html_text = self._download_text(url, warnings=[])
        if not html_text:
            return None, f"Não foi possível ler a página: {url}"

        product_id = self._first_match(
            html_text,
            [
                r'"idProduct":"(\d+)"',
                r'"item_id":"(\d+)"',
            ],
        )
        if not product_id:
            return None, None

        availability = self._first_match(
            html_text,
            [
                r'"availability":"(YES|NO)"',
                r'"availability":"(yes|no)"',
            ],
        )
        is_active = str(availability or "YES").upper() == "YES"
        if only_active and not is_active:
            return None, f"Produto inativo ignorado: {url}"

        name = self._decode_string(
            self._first_match(
                html_text,
                [
                    r'"nameProduct":"([^"]+)"',
                    r'<meta property="og:title" content="([^"]+)"',
                ],
            )
        )
        if name.endswith(" - Hse7e"):
            name = name[: -len(" - Hse7e")].strip()
        if not name:
            return None, f"Produto sem nome ignorado: {url}"

        price = self._normalize_price(
            self._first_match(
                html_text,
                [
                    r'"priceSell":"([0-9.,]+)"',
                    r'"price":"([0-9.,]+)"',
                ],
            )
        )
        if not price:
            return None, f"Produto sem preço válido ignorado: {url}"

        category = (
            self._decode_string(
                self._first_match(
                    html_text,
                    [
                        r'"category":"([^"]+)"',
                        r'"item_category2":"([^"]+)"',
                        r'"item_category":"([^"]+)"',
                    ],
                )
            )
            or None
        )

        image_url = self._extract_best_image_url(html_text=html_text)

        description = (
            self._decode_string(
                self._first_match(
                    html_text,
                    [
                        r'<meta property="og:description" content="([^"]+)"',
                    ],
                )
            )
            or None
        )
        if description in {"-", name}:
            description = None

        canonical = self._first_match(
            html_text,
            [
                r'<link rel="canonical" href="([^"]+)"',
            ],
        )
        # Keep sitemap URL as source of truth; canonical may point to category pages.
        product_url = self._normalize_url(url) or self._normalize_url(canonical or url)

        return {
            "name": name[:200],
            "description": description,
            "price": price,
            "image_url": image_url[:500] if image_url else None,
            "category": category[:100] if category else None,
            "is_active": is_active,
            "external_ref": str(product_id).strip(),
            "product_url": product_url,
        }, None

    def _extract_best_image_url(self, *, html_text: str) -> str | None:
        """Extract the most reliable product image URL from H7 pages.

        Some pages expose a generic placeholder/logo in og:image while the
        real image is available in urlImage/gallery blocks.
        """
        candidates: list[str] = []
        seen: set[str] = set()

        # Prefer explicit product payloads first, then OG/meta fallbacks.
        patterns = [
            r'"urlImage":"([^"]+)"',
            r'"image"\s*:\s*"([^"]+)"',
            r'<meta property="og:image" content="([^"]+)"',
            r'<img[^>]+class="[^"]*gallery-img[^"]*"[^>]+src="([^"]+)"',
            r'<img[^>]+class="[^"]*gallery-img[^"]*"[^>]+data-src="([^"]+)"',
            r'data-gallery="box-images".*?<img[^>]+src="([^"]+)"',
        ]

        for pattern in patterns:
            flags = re.IGNORECASE | re.DOTALL
            for match in re.finditer(pattern, html_text, flags=flags):
                raw = self._decode_string(str(match.group(1) or ""))
                normalized = self._normalize_url(raw)
                if not normalized or normalized in seen:
                    continue
                seen.add(normalized)
                candidates.append(normalized)

        for candidate in candidates:
            if not self._is_placeholder_image(candidate):
                return candidate

        return candidates[0] if candidates else None

    @staticmethod
    def _first_match(text: str, patterns: list[str]) -> str:
        for pattern in patterns:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if match and match.group(1):
                return str(match.group(1)).strip()
        return ""

    @staticmethod
    def _decode_string(value: str) -> str:
        text = (value or "").strip()
        if not text:
            return ""
        # Decode escaped JSON fragments only when explicit escape markers exist.
        # Applying unicode_escape blindly corrupts already-decoded latin text.
        if "\\/" in text:
            text = text.replace("\\/", "/")
        if re.search(r"\\u[0-9a-fA-F]{4}", text):
            try:
                text = bytes(text, "utf-8").decode("unicode_escape")
            except UnicodeDecodeError:
                pass
        text = html.unescape(text)
        text = text.replace("\xa0", " ")
        return " ".join(text.split()).strip()

    @staticmethod
    def _normalize_price(raw_price: Any) -> str:
        if raw_price is None:
            return ""
        if isinstance(raw_price, (int, float, Decimal)):
            try:
                return f"{Decimal(str(raw_price)).quantize(Decimal('0.01'))}"
            except (InvalidOperation, ValueError):
                return ""

        text = str(raw_price).strip()
        if not text:
            return ""
        lowered = text.lower()
        if lowered in _EMPTY_PRICE_VALUES:
            return ""

        cleaned = lowered.replace("r$", "").replace(" ", "")
        if "," in cleaned and "." in cleaned:
            if cleaned.rfind(",") > cleaned.rfind("."):
                cleaned = cleaned.replace(".", "").replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        elif "," in cleaned:
            cleaned = cleaned.replace(",", ".")

        cleaned = re.sub(r"[^0-9.]", "", cleaned)
        if cleaned.count(".") > 1 or not cleaned:
            return ""

        try:
            return f"{Decimal(cleaned).quantize(Decimal('0.01'))}"
        except (InvalidOperation, ValueError):
            return ""

    @staticmethod
    def _identity_key(name: str, category: str | None) -> str:
        def _norm(token: str) -> str:
            lowered = token.lower().strip()
            lowered = re.sub(r"[\W_]+", " ", lowered)
            return " ".join(lowered.split())

        return f"{_norm(name)}|{_norm(category or '')}"

    def _dedupe_products(self, products: list[dict[str, Any]], *, warnings: list[str]) -> list[dict[str, Any]]:
        deduped: dict[str, dict[str, Any]] = {}
        for item in products:
            external_ref = str(item.get("external_ref") or "").strip()
            identity = external_ref or self._identity_key(item["name"], item.get("category"))
            if identity in deduped:
                self._push_warning(
                    warnings,
                    f"Produto duplicado no sitemap ({item['name']}); mantendo a versão mais recente.",
                )
                current = deduped[identity]
                deduped[identity] = self._pick_better_duplicate(current=current, incoming=item)
                continue
            deduped[identity] = item
        return list(deduped.values())

    def _pick_better_duplicate(self, *, current: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
        current_image = str(current.get("image_url") or "").strip()
        incoming_image = str(incoming.get("image_url") or "").strip()
        current_good = bool(current_image) and not self._is_placeholder_image(current_image)
        incoming_good = bool(incoming_image) and not self._is_placeholder_image(incoming_image)

        # Keep whichever has a real product image; fallback to latest payload.
        if current_good and not incoming_good:
            return current
        if incoming_good and not current_good:
            return incoming
        return incoming

    @staticmethod
    def _normalize_url(value: str | None) -> str | None:
        if not value:
            return None
        text = html.unescape(str(value).strip())
        if not text:
            return None
        text = text.replace("\\/", "/")
        if text.startswith("//"):
            text = f"https:{text}"
        elif text.startswith("/"):
            text = f"https://www.hse7e.com.br{text}"

        parsed = urllib.parse.urlparse(text)
        if parsed.scheme not in {"http", "https"}:
            return None
        return text

    @staticmethod
    def _is_placeholder_image(url: str) -> bool:
        lowered = (url or "").lower()
        return any(
            token in lowered
            for token in [
                "/themes/",
                "/settings/",
                "empty.png",
                "h7logo",
                "logohse",
                "iconsite",
                "prancheta_",
            ]
        )

    @staticmethod
    def _is_promotion_candidate(
        *,
        name: Any,
        category: Any,
        product_url: Any,
    ) -> bool:
        normalized_name = H7CatalogSyncService._identity_token(str(name or ""))
        normalized_category = H7CatalogSyncService._identity_token(str(category or ""))
        normalized_url = H7CatalogSyncService._identity_token(str(product_url or ""))

        if "sale" in normalized_category:
            return True
        if re.search(r"(^|[^a-z0-9])off([^a-z0-9]|$)", normalized_name):
            return True
        return "/sale" in normalized_url or "-off" in normalized_url

    @staticmethod
    def _identity_token(value: str) -> str:
        lowered = (value or "").lower().strip()
        lowered = re.sub(r"\s+", " ", lowered)
        return lowered

    def _push_warning(self, warnings: list[str], message: str) -> None:
        if len(warnings) >= self.max_warnings:
            return
        warnings.append(message)
