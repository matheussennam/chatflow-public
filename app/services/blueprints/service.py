"""Blueprint generation, import preview, and application service."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.errors import ValidationAppError
from app.core.flow_validator import validate_flow_steps_strict
from app.domain.models import (
    AutomationFlow,
    CatalogItem,
    Channel,
    Template,
    TemplateMatchMode,
)
from app.services.blueprints.compiler import compile_flow
from app.services.blueprints.presets import NICHE_REGISTRY

_RUNTIME_STEP_TYPES = {
    "send_message",
    "send_buttons",
    "send_list",
    "ask_question",
    "capture_lead",
    "send_catalog",
    "send_coupon",
    "schedule",
    "delay",
    "condition",
    "handoff",
    "http_request",
}

_STATE_STEP_TYPE_MAP = {
    "message": "send_message",
    "question": "ask_question",
    "menu": "send_buttons",
    "handoff": "handoff",
    "end": "send_message",
}

_ALLOWED_MATCH_MODES = {"contains", "exact", "starts_with"}
_PRODUCT_SOURCE_ALIASES = ("products", "catalog", "catalog_items")
_EMPTY_PRICE_VALUES = {"", "-", "n/a", "na", "none", "null"}


class BlueprintService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def generate(self, *, niche: str) -> dict[str, Any]:
        """Generate a complete blueprint for the given niche."""
        entry = NICHE_REGISTRY.get(niche)
        if not entry:
            available = ", ".join(sorted(NICHE_REGISTRY))
            raise ValidationAppError(
                message=f"Niche '{niche}' not supported. Available: {available}",
                code="unsupported_niche",
            )

        templates = entry["templates"]
        raw_flows = entry["flows"]
        products = self._normalize_products(entry.get("products", []), warnings=[])

        # Compile named-state flows to indexed format
        compiled_flows = [compile_flow(f) for f in raw_flows]
        json_final = {
            "templates": templates,
            "flows": compiled_flows,
            "products": products,
            "global_fallback": entry.get(
                "global_fallback",
                {
                    "text": (
                        "Não tenho certeza se entendi 😅\n\n"
                        "Você quer:\n1️⃣ visitar a loja\n2️⃣ retirar um pedido\n"
                        "3️⃣ ver catálogo\n4️⃣ falar com um atendente"
                    )
                },
            ),
            "timeouts": entry.get(
                "timeouts",
                {
                    "after_15_minutes": {
                        "text": "Oi! Só passando para ver se ainda posso te ajudar 😊",
                    },
                    "after_24_hours": {
                        "text": ("Vou encerrar nossa conversa por enquanto, mas quando quiser é só me chamar!"),
                    },
                },
            ),
            "analytics": entry.get("analytics", {}),
        }

        return {
            "niche": niche,
            "templates": templates,
            "flows": compiled_flows,
            "products": products,
            "json_final": json_final,
            "summary": {
                "template_count": len(templates),
                "flow_count": len(compiled_flows),
                "product_count": len(products),
            },
        }

    def preview_import(
        self,
        *,
        payload_text: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Parse and normalize a pasted JSON payload without writing to DB."""
        source = self._parse_payload(payload_text=payload_text, payload=payload)
        detected_format, templates_data, flows_data, products_data, warnings = self._normalize_payload(source)
        return {
            "detected_format": detected_format,
            "templates": templates_data,
            "flows": flows_data,
            "products": products_data,
            "summary": {
                "template_count": len(templates_data),
                "flow_count": len(flows_data),
                "product_count": len(products_data),
            },
            "warnings": warnings,
        }

    def apply(
        self,
        *,
        company_id: str,
        templates_data: list[dict[str, Any]],
        flows_data: list[dict[str, Any]],
        products_data: list[dict[str, Any]] | None = None,
        upsert_flows: bool = True,
        activate_flows: bool = True,
        upsert_catalog: bool = True,
    ) -> dict[str, Any]:
        """Bulk create/update templates, flows, and catalog products from a blueprint.

        Templates are upserted by (company_id, key).
        Flows are upserted by (company_id, name) when upsert_flows=True.
        Everything runs in a single transaction.
        """
        normalized_products = products_data or []
        templates_applied = 0
        flows_applied = 0
        catalog_applied = 0
        template_created = 0
        template_updated = 0
        flow_created = 0
        flow_updated = 0
        catalog_created = 0
        catalog_updated = 0

        try:
            for t in templates_data:
                self._validate_template_payload(t)
                existing = (
                    self.db.query(Template)
                    .filter(
                        Template.company_id == company_id,
                        Template.key == t["key"],
                    )
                    .first()
                )

                if existing:
                    existing.name = t.get("name", existing.name)
                    existing.match_mode = TemplateMatchMode(t.get("match_mode", "contains"))
                    existing.match_value = t.get("match_value", existing.match_value)
                    existing.response_text = t.get("response_text", existing.response_text)
                    existing.priority = t.get("priority", 100)
                    existing.is_active = t.get("is_active", True)
                    existing.channel = Channel(t["channel"]) if t.get("channel") else None
                    template_updated += 1
                else:
                    template = Template(
                        company_id=company_id,
                        key=t["key"],
                        name=t.get("name", t["key"]),
                        channel=Channel(t["channel"]) if t.get("channel") else None,
                        match_mode=TemplateMatchMode(t.get("match_mode", "contains")),
                        match_value=t["match_value"],
                        response_text=t["response_text"],
                        priority=t.get("priority", 100),
                        is_active=t.get("is_active", True),
                    )
                    self.db.add(template)
                    template_created += 1

                templates_applied += 1

            for f in flows_data:
                validate_flow_steps_strict(f.get("steps", []))

                flow_name = str(f["name"]).strip()
                flow_status = f.get("status", "active" if activate_flows else "draft")
                existing_flow = None
                if upsert_flows:
                    existing_flow = (
                        self.db.query(AutomationFlow)
                        .filter(
                            AutomationFlow.company_id == company_id,
                            func.lower(AutomationFlow.name) == flow_name.lower(),
                        )
                        .first()
                    )

                if existing_flow:
                    existing_flow.description = f.get("description", existing_flow.description)
                    existing_flow.trigger_keywords = f.get("trigger_keywords", existing_flow.trigger_keywords)
                    existing_flow.steps = f.get("steps", existing_flow.steps)
                    existing_flow.status = flow_status
                    flow_updated += 1
                else:
                    flow = AutomationFlow(
                        company_id=company_id,
                        name=flow_name,
                        description=f.get("description", ""),
                        trigger_keywords=f.get("trigger_keywords", []),
                        steps=f.get("steps", []),
                        status=flow_status,
                    )
                    self.db.add(flow)
                    flow_created += 1
                flows_applied += 1

            existing_catalog = self.db.query(CatalogItem).filter(CatalogItem.company_id == company_id).all()
            existing_catalog_by_key = {
                self._catalog_identity_key(item.name, item.category): item for item in existing_catalog
            }

            for product in normalized_products:
                key = self._catalog_identity_key(product["name"], product.get("category"))
                existing_item = existing_catalog_by_key.get(key)
                if existing_item and upsert_catalog:
                    existing_item.name = product["name"]
                    existing_item.description = product.get("description")
                    existing_item.price = product["price"]
                    existing_item.image_url = product.get("image_url")
                    existing_item.category = product.get("category")
                    existing_item.is_active = product.get("is_active", True)
                    metadata_json = dict(existing_item.metadata_json or {})
                    if product.get("external_ref"):
                        metadata_json["external_ref"] = product["external_ref"]
                    existing_item.metadata_json = metadata_json
                    catalog_updated += 1
                    catalog_applied += 1
                    continue
                if existing_item and not upsert_catalog:
                    continue

                metadata_json: dict[str, Any] = {}
                if product.get("external_ref"):
                    metadata_json["external_ref"] = product["external_ref"]
                new_item = CatalogItem(
                    company_id=company_id,
                    name=product["name"],
                    description=product.get("description"),
                    price=product["price"],
                    image_url=product.get("image_url"),
                    category=product.get("category"),
                    is_active=product.get("is_active", True),
                    metadata_json=metadata_json,
                )
                self.db.add(new_item)
                existing_catalog_by_key[key] = new_item
                catalog_created += 1
                catalog_applied += 1

            self.db.commit()

            return {
                "applied": True,
                "templates_applied": templates_applied,
                "flows_applied": flows_applied,
                "catalog_applied": catalog_applied,
                "templates": {
                    "created": template_created,
                    "updated": template_updated,
                },
                "flows": {
                    "created": flow_created,
                    "updated": flow_updated,
                },
                "catalog": {
                    "created": catalog_created,
                    "updated": catalog_updated,
                },
            }

        except ValidationAppError:
            self.db.rollback()
            raise
        except Exception:
            self.db.rollback()
            raise

    def apply_import(
        self,
        *,
        company_id: str,
        payload_text: str | None = None,
        payload: dict[str, Any] | None = None,
        upsert_flows: bool = True,
        activate_flows: bool = True,
        upsert_catalog: bool = True,
    ) -> dict[str, Any]:
        """Normalize imported payload and apply it in one call."""
        source = self._parse_payload(payload_text=payload_text, payload=payload)
        detected_format, templates_data, flows_data, products_data, warnings = self._normalize_payload(source)
        result = self.apply(
            company_id=company_id,
            templates_data=templates_data,
            flows_data=flows_data,
            products_data=products_data,
            upsert_flows=upsert_flows,
            activate_flows=activate_flows,
            upsert_catalog=upsert_catalog,
        )
        result["detected_format"] = detected_format
        result["warnings"] = warnings
        return result

    def _parse_payload(
        self,
        *,
        payload_text: str | None,
        payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if payload is not None:
            if not isinstance(payload, dict):
                raise ValidationAppError(
                    message="payload must be an object",
                    code="blueprint_payload_invalid",
                )
            return payload

        if not payload_text or not payload_text.strip():
            raise ValidationAppError(
                message="payload_text is required when payload is not provided",
                code="blueprint_payload_missing",
            )

        clean_text = self._extract_json_text(payload_text)

        try:
            parsed = json.loads(clean_text)
        except json.JSONDecodeError as exc:
            raise ValidationAppError(
                message=f"Invalid JSON: {exc.msg}",
                code="blueprint_payload_invalid_json",
            ) from exc

        if isinstance(parsed, dict) and "JSON_FINAL" in parsed and isinstance(parsed["JSON_FINAL"], dict):
            return parsed["JSON_FINAL"]
        if not isinstance(parsed, dict):
            raise ValidationAppError(
                message="Top-level JSON must be an object",
                code="blueprint_payload_invalid",
            )
        return parsed

    @staticmethod
    def _extract_json_text(raw: str) -> str:
        text = (raw or "").strip()

        # Support markdown fenced blocks: ```json ... ```
        fenced = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, flags=re.IGNORECASE)
        if fenced:
            text = fenced.group(1).strip()

        # If text includes extra commentary, extract the largest JSON object span
        first_obj = text.find("{")
        last_obj = text.rfind("}")
        if first_obj != -1 and last_obj != -1 and first_obj < last_obj:
            candidate = text[first_obj : last_obj + 1].strip()
            if candidate:
                return candidate

        return text

    def _normalize_payload(
        self,
        source: dict[str, Any],
    ) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[str]]:
        warnings: list[str] = []
        detected = "raw_object"

        templates_source = source.get("templates", [])
        flows_source = source.get("flows")
        if flows_source is None:
            flows_source = source.get("automations")
        products_source: list[dict[str, Any]] | None = None
        for alias in _PRODUCT_SOURCE_ALIASES:
            maybe = source.get(alias)
            if maybe is not None:
                products_source = maybe
                break
        if products_source is None and source.get("catalog_snapshot") is not None:
            products_source = source.get("catalog_snapshot")

        if isinstance(source.get("flowSteps"), list):
            detected = "json_final_flowsteps"
            flow_name = str(source.get("flow_name") or source.get("flowName") or "Fluxo Importado").strip()
            description = str(source.get("description") or "Fluxo importado por JSON").strip()
            trigger_keywords = source.get("trigger_keywords") or source.get("triggerKeywords") or []
            if isinstance(trigger_keywords, str):
                trigger_keywords = [x.strip() for x in trigger_keywords.split(",") if x.strip()]
            flows_source = [
                {
                    "name": flow_name,
                    "description": description,
                    "trigger_keywords": trigger_keywords,
                    "steps": source["flowSteps"],
                    "status": source.get("status", "active"),
                }
            ]
        elif isinstance(source.get("JSON_FINAL"), dict):
            detected = "json_final_wrapped"
        elif "templates" in source and ("flows" in source or "automations" in source):
            detected = "templates_and_flows"

        if not isinstance(templates_source, list):
            raise ValidationAppError(
                message="templates must be a list",
                code="blueprint_templates_invalid",
            )
        if flows_source is None:
            flows_source = []
        if not isinstance(flows_source, list):
            raise ValidationAppError(
                message="flows/automations must be a list",
                code="blueprint_flows_invalid",
            )
        if products_source is None:
            products_source = []
        if not isinstance(products_source, list):
            raise ValidationAppError(
                message="products/catalog/catalog_items must be a list",
                code="blueprint_products_invalid",
            )

        templates_data = self._normalize_templates(templates_source)
        flows_data = self._normalize_flows(flows_source, warnings)
        products_data = self._normalize_products(products_source, warnings)
        return detected, templates_data, flows_data, products_data, warnings

    def _normalize_templates(self, templates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        for item in templates:
            if not isinstance(item, dict):
                raise ValidationAppError(
                    message="Each template must be an object",
                    code="blueprint_template_invalid",
                )
            expanded = self._expand_template_variations(item)
            for template in expanded:
                key = template["key"]
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                self._validate_template_payload(template)
                normalized.append(template)
        return normalized

    def _expand_template_variations(self, template: dict[str, Any]) -> list[dict[str, Any]]:
        key = str(template.get("key") or "").strip() or self._slugify(str(template.get("name") or "template"))
        name = str(template.get("name") or key).strip()
        channel = template.get("channel")
        match_mode = str(template.get("match_mode") or "contains").strip()
        response_text = str(template.get("response_text") or template.get("message") or "").strip()
        priority = int(template.get("priority") or 100)
        is_active = bool(template.get("is_active", True))

        values: list[str] = []
        raw_value = template.get("match_value")
        if isinstance(raw_value, str) and raw_value.strip():
            values.append(raw_value.strip())
        elif isinstance(raw_value, list):
            values.extend([str(v).strip() for v in raw_value if str(v).strip()])

        variations = template.get("variations_user_messages") or template.get("variations")
        if isinstance(variations, list):
            values.extend([str(v).strip() for v in variations if str(v).strip()])

        if not values:
            values = [key.replace("_", " ")]

        dedup_values: list[str] = []
        dedup_seen: set[str] = set()
        for v in values:
            token = " ".join(v.lower().split())
            if token in dedup_seen:
                continue
            dedup_seen.add(token)
            dedup_values.append(v)

        rows: list[dict[str, Any]] = []
        for idx, phrase in enumerate(dedup_values):
            row_key = key if idx == 0 else f"{key}__v{idx + 1}"
            row_name = name if idx == 0 else f"{name} (var {idx + 1})"
            rows.append(
                {
                    "key": row_key[:100],
                    "name": row_name[:150],
                    "channel": channel,
                    "match_mode": match_mode,
                    "match_value": phrase[:255],
                    "response_text": response_text,
                    "priority": priority,
                    "is_active": is_active,
                }
            )
        return rows

    def _normalize_flows(
        self,
        flows: list[dict[str, Any]],
        warnings: list[str],
    ) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for item in flows:
            if not isinstance(item, dict):
                raise ValidationAppError(
                    message="Each flow must be an object",
                    code="blueprint_flow_invalid",
                )

            flow = self._normalize_single_flow(item, warnings)
            validate_flow_steps_strict(flow["steps"])
            normalized.append(flow)
        return normalized

    def _normalize_single_flow(self, flow: dict[str, Any], warnings: list[str]) -> dict[str, Any]:
        name = str(flow.get("name") or "Fluxo Importado").strip()
        description = str(flow.get("description") or "").strip()
        trigger_keywords = flow.get("trigger_keywords", [])
        if isinstance(trigger_keywords, str):
            trigger_keywords = [x.strip() for x in trigger_keywords.split(",") if x.strip()]
        if not isinstance(trigger_keywords, list):
            trigger_keywords = []
        trigger_keywords = [str(k).strip() for k in trigger_keywords if str(k).strip()]

        raw_steps = flow.get("steps")
        if not isinstance(raw_steps, list):
            raise ValidationAppError(
                message=f"Flow '{name}' must have a steps list",
                code="blueprint_flow_steps_invalid",
            )

        status = str(flow.get("status") or "active").strip().lower()
        if status not in {"active", "draft", "paused"}:
            status = "active"

        if raw_steps and isinstance(raw_steps[0], dict) and "state_id" in raw_steps[0]:
            compiled_steps = self._compile_state_steps(raw_steps, warnings)
        elif raw_steps and isinstance(raw_steps[0], dict) and "id" in raw_steps[0]:
            compiled = compile_flow(
                {
                    "name": name,
                    "description": description,
                    "trigger_keywords": trigger_keywords,
                    "steps": raw_steps,
                    "status": status,
                }
            )
            compiled_steps = compiled["steps"]
            status = compiled.get("status", status)
        elif raw_steps and isinstance(raw_steps[0], dict):
            # Already runtime style
            compiled_steps = raw_steps
        else:
            raise ValidationAppError(
                message=f"Flow '{name}' has invalid steps format",
                code="blueprint_flow_steps_invalid",
            )

        return {
            "name": name,
            "description": description,
            "trigger_keywords": trigger_keywords,
            "steps": compiled_steps,
            "status": status,
        }

    def _normalize_products(
        self,
        products: list[dict[str, Any]],
        warnings: list[str],
    ) -> list[dict[str, Any]]:
        normalized_rows: list[dict[str, Any]] = []
        key_to_index: dict[str, int] = {}

        for idx, item in enumerate(products):
            if not isinstance(item, dict):
                warnings.append(f"Produto na posição {idx} ignorado: formato inválido.")
                continue

            name = str(item.get("name") or "").strip()
            if not name:
                warnings.append(f"Produto na posição {idx} ignorado: campo 'name' é obrigatório.")
                continue

            raw_price = item.get("price")
            if raw_price in (None, ""):
                raw_price = item.get("price_brl")
            if raw_price in (None, ""):
                raw_price = item.get("valor")
            price = self._normalize_price(raw_price)
            if not price:
                warnings.append(f"Produto '{name}' ignorado: preço inválido ({raw_price!r}).")
                continue

            category = str(item.get("category") or item.get("categoria") or item.get("segment") or "").strip() or None
            description = str(item.get("description") or "").strip() or None
            image_url = str(item.get("image_url") or item.get("image") or item.get("imageUrl") or "").strip() or None
            external_ref = (
                str(item.get("external_ref") or item.get("sku") or item.get("external_id") or "").strip() or None
            )
            is_active = bool(item.get("is_active", True))

            normalized_item = {
                "name": name[:200],
                "description": description,
                "price": price[:50],
                "image_url": image_url[:500] if image_url else None,
                "category": category[:100] if category else None,
                "is_active": is_active,
                "external_ref": external_ref[:120] if external_ref else None,
            }

            identity = self._catalog_identity_key(
                normalized_item["name"],
                normalized_item.get("category"),
            )
            existing_index = key_to_index.get(identity)
            if existing_index is not None:
                warnings.append(
                    f"Produto duplicado '{normalized_item['name']}' (categoria: "
                    f"{normalized_item.get('category') or 'sem categoria'}) no payload: "
                    "mantido o último."
                )
                normalized_rows[existing_index] = normalized_item
                continue

            key_to_index[identity] = len(normalized_rows)
            normalized_rows.append(normalized_item)

        return normalized_rows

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
        if cleaned.count(".") > 1:
            return ""
        if not cleaned:
            return ""

        try:
            return f"{Decimal(cleaned).quantize(Decimal('0.01'))}"
        except (InvalidOperation, ValueError):
            return ""

    @staticmethod
    def _catalog_identity_key(name: str, category: str | None) -> str:
        def _normalize_token(value: str) -> str:
            lowered = value.lower().strip()
            lowered = re.sub(r"[\W_]+", " ", lowered)
            lowered = " ".join(lowered.split())
            return lowered

        return f"{_normalize_token(name)}|{_normalize_token(category or '')}"

    def _compile_state_steps(
        self,
        steps: list[dict[str, Any]],
        warnings: list[str],
    ) -> list[dict[str, Any]]:
        id_to_index: dict[str, int] = {}
        for idx, step in enumerate(steps):
            state_id = str(step.get("state_id") or "").strip()
            if not state_id:
                raise ValidationAppError(
                    message=f"Flow step {idx} missing state_id",
                    code="blueprint_compile_error",
                )
            if state_id in id_to_index:
                raise ValidationAppError(
                    message=f"Duplicated state_id '{state_id}'",
                    code="blueprint_compile_error",
                )
            id_to_index[state_id] = idx

        def _resolve_target(value: Any, context: str) -> int:
            if isinstance(value, int):
                return value
            if isinstance(value, str):
                ref = value.strip()
                if ref in id_to_index:
                    return id_to_index[ref]
                if ref.isdigit():
                    return int(ref)
            raise ValidationAppError(
                message=f"{context}: unknown target '{value}'",
                code="blueprint_compile_error",
            )

        compiled_steps: list[dict[str, Any]] = []
        has_handoff = False

        for idx, step in enumerate(steps):
            step_type = str(step.get("type") or "").strip().lower()
            config = step.get("config") if isinstance(step.get("config"), dict) else {}
            mapped_type = _STATE_STEP_TYPE_MAP.get(step_type, step_type)
            on_response = step.get("on_response") if isinstance(step.get("on_response"), dict) else {}
            compiled: dict[str, Any] = {"config": {}}

            if mapped_type == "action":
                action_name = str(config.get("action_name") or config.get("action") or "").strip().lower()
                if action_name in {"send_catalog", "show_catalog"}:
                    compiled["type"] = "send_catalog"
                    payload = config.get("payload") if isinstance(config.get("payload"), dict) else {}
                    category = payload.get("segment") or config.get("category")
                    compiled["config"] = {"category": category} if category else {}
                elif action_name in {"send_coupon"}:
                    compiled["type"] = "send_coupon"
                    payload = config.get("payload") if isinstance(config.get("payload"), dict) else {}
                    coupon_code = payload.get("coupon_code") or config.get("coupon_code")
                    compiled["config"] = {"coupon_code": str(coupon_code or "").strip()}
                elif action_name in {"schedule", "create_appointment"}:
                    compiled["type"] = "schedule"
                    payload = config.get("payload") if isinstance(config.get("payload"), dict) else {}
                    compiled["config"] = payload or config
                elif action_name in {"handoff", "request_handoff"}:
                    compiled["type"] = "handoff"
                    compiled["config"] = {"text": config.get("text") or "Vou te conectar com um atendente agora 😊"}
                    has_handoff = True
                else:
                    compiled["type"] = "send_message"
                    compiled["config"] = {"text": config.get("text") or "Perfeito! Já estou cuidando disso por aqui 😊"}
                    warnings.append(f"Ação desconhecida '{action_name}' convertida para SEND_MESSAGE.")
            elif mapped_type == "ask_question":
                compiled["type"] = "ask_question"
                variable = config.get("variable")
                extract = on_response.get("extract") if isinstance(on_response.get("extract"), dict) else {}
                save_to = str(extract.get("save_to") or "").strip()
                if not variable and save_to:
                    variable = save_to.split(".")[-1]
                compiled["config"] = {
                    "text": str(config.get("text") or "").strip(),
                    "variable": str(variable or "answer").strip(),
                }
            elif mapped_type == "send_buttons":
                options = config.get("options")
                buttons = config.get("buttons")
                if not isinstance(buttons, list):
                    buttons = []
                if isinstance(options, list):
                    option_buttons = []
                    for i, opt in enumerate(options):
                        if not isinstance(opt, dict):
                            continue
                        option_id = str(opt.get("id") or f"opt_{i + 1}")
                        title = str(opt.get("label") or opt.get("title") or option_id)
                        option_buttons.append({"id": option_id, "title": title})
                    if option_buttons:
                        buttons = option_buttons
                compiled["type"] = "send_buttons"
                compiled["config"] = {
                    "text": str(config.get("text") or "").strip(),
                    "buttons": buttons,
                }
                routes = on_response.get("routes") if isinstance(on_response.get("routes"), dict) else {}
                if routes:
                    compiled["on_response"] = {
                        str(btn_id): _resolve_target(target, f"step {idx} route {btn_id}")
                        for btn_id, target in routes.items()
                    }
            elif mapped_type == "handoff":
                compiled["type"] = "handoff"
                compiled["config"] = {
                    "text": str(config.get("text") or "Claro! Vou te conectar com um atendente agora 😊").strip()
                }
                has_handoff = True
            elif mapped_type == "send_message":
                compiled["type"] = "send_message"
                compiled["config"] = {"text": str(config.get("text") or "").strip()}
                if step_type == "end":
                    compiled["config"]["terminal"] = True
            elif mapped_type in _RUNTIME_STEP_TYPES:
                compiled["type"] = mapped_type
                compiled["config"] = config
                if mapped_type == "handoff":
                    has_handoff = True
            else:
                raise ValidationAppError(
                    message=f"Unsupported step type '{step_type}'",
                    code="blueprint_compile_error",
                )

            if "on_response" not in compiled and isinstance(on_response, dict):
                flat_routes = {
                    str(k): _resolve_target(v, f"step {idx} on_response[{k}]")
                    for k, v in on_response.items()
                    if isinstance(v, (str, int))
                }
                if flat_routes:
                    compiled["on_response"] = flat_routes

            next_ref = step.get("next_step")
            if next_ref is None:
                next_ref = step.get("next")
            if next_ref is not None:
                compiled["next_step"] = _resolve_target(next_ref, f"step {idx} next_step")

            compiled_steps.append(compiled)

        if not has_handoff:
            compiled_steps.append(
                {
                    "type": "handoff",
                    "config": {"text": "Claro! Vou te conectar com um atendente agora 😊"},
                }
            )
            warnings.append("Fluxo sem HANDOFF: foi adicionado um passo HANDOFF no final.")

        return compiled_steps

    def _validate_template_payload(self, template: dict[str, Any]) -> None:
        if not str(template.get("key") or "").strip():
            raise ValidationAppError(
                message="Template key is required",
                code="blueprint_template_key_required",
            )
        if not str(template.get("name") or "").strip():
            raise ValidationAppError(
                message=f"Template '{template.get('key')}' name is required",
                code="blueprint_template_name_required",
            )
        mode = str(template.get("match_mode") or "contains").strip()
        if mode not in _ALLOWED_MATCH_MODES:
            raise ValidationAppError(
                message=f"Template '{template.get('key')}' invalid match_mode '{mode}'",
                code="blueprint_template_match_mode_invalid",
            )
        if not str(template.get("match_value") or "").strip():
            raise ValidationAppError(
                message=f"Template '{template.get('key')}' match_value is required",
                code="blueprint_template_match_value_required",
            )
        if not str(template.get("response_text") or "").strip():
            raise ValidationAppError(
                message=f"Template '{template.get('key')}' response_text is required",
                code="blueprint_template_response_required",
            )

    @staticmethod
    def _slugify(value: str) -> str:
        value = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower())
        value = value.strip("_")
        return value[:80] or "template"
