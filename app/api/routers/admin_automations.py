from __future__ import annotations

import copy
import re
import uuid as _uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.dependencies import get_company_id_from_user, get_current_user, get_db, require_admin_mode
from app.core.errors import NotFoundError
from app.core.flow_validator import validate_flow_steps_strict
from app.domain.models import AutomationFlow

router = APIRouter(
    prefix="/admin/automations",
    tags=["automations"],
    dependencies=[Depends(get_current_user), Depends(require_admin_mode)],
)


class CreateFlowRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=1000)
    trigger_keywords: list[str] = Field(default_factory=list)
    steps: list[dict[str, Any]] = Field(default_factory=list)
    status: str = Field(default="draft")


class FlowResponse(BaseModel):
    id: _uuid.UUID
    company_id: str
    name: str
    description: str | None
    trigger_keywords: list[str]
    steps: list[dict[str, Any]]
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CatalogLegacyMigrationResponse(BaseModel):
    scanned: int
    migrated: int
    unchanged: int
    failed: int
    dry_run: bool = False
    details: list[dict[str, Any]] = Field(default_factory=list)


def _normalize_flow_status(raw_status: Any) -> str:
    token = str(raw_status or "draft").strip().lower()
    if token == "active":
        return "ACTIVE"
    if token == "paused":
        return "PAUSED"
    return "DRAFT"


def _parse_flow_uuid(flow_id: str) -> _uuid.UUID:
    try:
        return _uuid.UUID(str(flow_id))
    except (TypeError, ValueError) as exc:
        raise NotFoundError("Flow not found") from exc


def _to_bool(value: Any, *, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        token = value.strip().lower()
        if token in {"false", "0", "off", "nao", "não"}:
            return False
        if token in {"true", "1", "on", "sim"}:
            return True
    return bool(value)


def _to_page_size(value: Any, *, default: int = 8) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(3, min(parsed, 30))


def _is_legacy_catalog_step(step: dict[str, Any]) -> bool:
    if str(step.get("type") or "").strip().lower() != "send_catalog":
        return False
    config = step.get("config") or {}
    if not isinstance(config, dict):
        return True
    view = str(config.get("view") or "legacy").strip().lower()
    return view == "legacy"


def _rewrite_catalog_text(text: str) -> tuple[str, bool]:
    if not isinstance(text, str) or not text:
        return text, False

    changed = False

    def _replace(match: re.Match[str]) -> str:
        nonlocal changed
        changed = True
        token = match.group(0)
        return "Catálogo" if token[:1].isupper() else "catálogo"

    rewritten = re.sub(r"\bnovidades?\b", _replace, text, flags=re.IGNORECASE)
    return rewritten, changed


def _rewrite_catalog_option_id(value: Any) -> tuple[Any, bool]:
    if not isinstance(value, str):
        return value, False
    token = value.strip().lower()
    if token == "see_news":
        return "see_catalog", True
    return value, False


_CATALOG_ROUTE_KEYS = {
    "news",
    "catalog",
    "catalogo",
    "see_catalog",
    "see_news",
    "categories",
}


def _rewrite_step_catalog_copy(step: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    cloned = copy.deepcopy(step)
    changed = False
    rewritten_ids: dict[str, str] = {}

    config = cloned.get("config")
    if isinstance(config, dict):
        for text_key in ("text", "header", "footer", "button_text", "title", "description"):
            if isinstance(config.get(text_key), str):
                updated_text, updated = _rewrite_catalog_text(str(config[text_key]))
                if updated:
                    config[text_key] = updated_text
                    changed = True

        buttons = config.get("buttons")
        if isinstance(buttons, list):
            for button in buttons:
                if not isinstance(button, dict):
                    continue
                old_id = button.get("id")
                new_id, id_changed = _rewrite_catalog_option_id(old_id)
                if id_changed:
                    button["id"] = new_id
                    rewritten_ids[str(old_id)] = str(new_id)
                    changed = True
                for text_key in ("title", "description"):
                    if isinstance(button.get(text_key), str):
                        updated_text, updated = _rewrite_catalog_text(str(button[text_key]))
                        if updated:
                            button[text_key] = updated_text
                            changed = True

        sections = config.get("sections")
        if isinstance(sections, list):
            for section in sections:
                if not isinstance(section, dict):
                    continue
                if isinstance(section.get("title"), str):
                    updated_text, updated = _rewrite_catalog_text(str(section["title"]))
                    if updated:
                        section["title"] = updated_text
                        changed = True
                rows = section.get("rows")
                if not isinstance(rows, list):
                    continue
                for row in rows:
                    if not isinstance(row, dict):
                        continue
                    old_id = row.get("id")
                    new_id, id_changed = _rewrite_catalog_option_id(old_id)
                    if id_changed:
                        row["id"] = new_id
                        rewritten_ids[str(old_id)] = str(new_id)
                        changed = True
                    for text_key in ("title", "description"):
                        if isinstance(row.get(text_key), str):
                            updated_text, updated = _rewrite_catalog_text(str(row[text_key]))
                            if updated:
                                row[text_key] = updated_text
                                changed = True

    on_response = cloned.get("on_response")
    if isinstance(on_response, dict):
        remapped: dict[Any, Any] = {}
        key_changed = False
        for key, value in on_response.items():
            new_key = key
            if isinstance(key, str):
                if key in rewritten_ids:
                    new_key = rewritten_ids[key]
                else:
                    rewritten_id, rewritten = _rewrite_catalog_option_id(key)
                    if rewritten:
                        new_key = rewritten_id
                rewritten_text, text_changed = _rewrite_catalog_text(str(new_key))
                if text_changed:
                    new_key = rewritten_text
                if new_key != key:
                    key_changed = True
            remapped[new_key] = value
        if key_changed:
            cloned["on_response"] = remapped
            changed = True

    branches = cloned.get("branches")
    if isinstance(branches, dict):
        remapped: dict[Any, Any] = {}
        key_changed = False
        for key, value in branches.items():
            new_key = key
            if isinstance(key, str):
                if key in rewritten_ids:
                    new_key = rewritten_ids[key]
                else:
                    rewritten_id, rewritten = _rewrite_catalog_option_id(key)
                    if rewritten:
                        new_key = rewritten_id
            if new_key != key:
                key_changed = True
            remapped[new_key] = value
        if key_changed:
            cloned["branches"] = remapped
            changed = True

    return cloned, changed


def _migrate_catalog_steps(steps: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
    old_steps = list(steps or [])
    rewritten_steps: list[dict[str, Any]] = []
    rewritten_changed = False
    for step in old_steps:
        rewritten, changed = _rewrite_step_catalog_copy(step)
        rewritten_steps.append(rewritten)
        if changed:
            rewritten_changed = True

    working_steps = rewritten_steps
    legacy_indexes = [idx for idx, step in enumerate(working_steps) if _is_legacy_catalog_step(step)]
    legacy_changed = False

    if legacy_indexes:
        old_len = len(working_steps)
        new_len = old_len + (2 * len(legacy_indexes))
        old_to_new_start: dict[int, int] = {}
        cursor = 0
        legacy_set = set(legacy_indexes)
        for idx in range(old_len):
            old_to_new_start[idx] = cursor
            cursor += 3 if idx in legacy_set else 1

        def remap_index(target: Any) -> Any:
            if not isinstance(target, int):
                return target
            if target < 0:
                return target
            if target in old_to_new_start:
                return old_to_new_start[target]
            if target == old_len:
                return new_len
            return target + (new_len - old_len)

        migrated_steps: list[dict[str, Any]] = []
        for idx, step in enumerate(working_steps):
            if idx not in legacy_set:
                cloned = copy.deepcopy(step)
                if "next_step" in cloned:
                    cloned["next_step"] = remap_index(cloned.get("next_step"))
                if isinstance(cloned.get("on_response"), dict):
                    cloned["on_response"] = {key: remap_index(value) for key, value in cloned["on_response"].items()}
                migrated_steps.append(cloned)
                continue

            config = step.get("config") or {}
            if not isinstance(config, dict):
                config = {}

            show_only_active = _to_bool(config.get("show_only_active"), default=True)
            page_size = _to_page_size(config.get("page_size"), default=8)
            category_var = str(config.get("variable") or "catalog_category").strip() or "catalog_category"
            product_var = "catalog_product_id"

            start_idx = old_to_new_start[idx]
            target_after_detail = remap_index(step.get("next_step", idx + 1))

            categories_step = {
                "type": "send_catalog",
                "config": {
                    "view": "categories",
                    "interactive": True,
                    "variable": category_var,
                    "page_size": page_size,
                    "show_only_active": show_only_active,
                },
                "next_step": start_idx + 1,
            }
            products_step = {
                "type": "send_catalog",
                "config": {
                    "view": "products",
                    "interactive": True,
                    "category_from": category_var,
                    "variable": product_var,
                    "page_size": page_size,
                    "show_only_active": show_only_active,
                },
                "next_step": start_idx + 2,
            }
            detail_step = {
                "type": "send_catalog",
                "config": {
                    "view": "product_detail",
                    "product_from": product_var,
                    "show_only_active": show_only_active,
                },
            }
            if isinstance(target_after_detail, int):
                detail_step["next_step"] = target_after_detail

            migrated_steps.extend([categories_step, products_step, detail_step])

        working_steps = migrated_steps
        legacy_changed = True

    with_hub, hub_changed = _inject_catalog_hub(working_steps)
    changed = rewritten_changed or legacy_changed or hub_changed
    return with_hub, changed


def _inject_catalog_hub(steps: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], bool]:
    if not steps:
        return steps, False

    idx_cat = -1
    for idx, step in enumerate(steps):
        if str(step.get("type") or "").strip().lower() != "send_catalog":
            continue
        config = step.get("config") or {}
        if not isinstance(config, dict):
            continue
        if str(config.get("view") or "").strip().lower() != "categories":
            continue
        if _to_bool(config.get("promotions_only"), default=False):
            continue
        idx_cat = idx
        break

    if idx_cat < 0:
        return steps, False

    # Only inject when there is an explicit catalog branch pointing to categories.
    has_catalog_route_to_categories = idx_cat == 0
    for step in steps:
        for container_name in ("on_response", "branches"):
            mapping = step.get(container_name)
            if not isinstance(mapping, dict):
                continue
            for key, value in mapping.items():
                if (
                    isinstance(key, str)
                    and key.strip().lower() in _CATALOG_ROUTE_KEYS
                    and isinstance(value, int)
                    and value == idx_cat
                ):
                    has_catalog_route_to_categories = True
                    break
            if has_catalog_route_to_categories:
                break
        if has_catalog_route_to_categories:
            break

    if not has_catalog_route_to_categories:
        return steps, False

    if any(
        str(step.get("type") or "").strip().lower() == "send_buttons"
        and isinstance(step.get("on_response"), dict)
        and {"categories", "promotions", "payment"}.issubset(set(step["on_response"].keys()))
        for step in steps
    ):
        return steps, False

    details_idx = idx_cat + 2
    if details_idx >= len(steps):
        return steps, False
    details_step = steps[details_idx]
    if str(details_step.get("type") or "").strip().lower() != "send_catalog":
        return steps, False
    details_cfg = details_step.get("config") or {}
    if str(details_cfg.get("view") or "").strip().lower() != "product_detail":
        return steps, False

    target_after_detail = details_step.get("next_step", details_idx + 1)

    def remap_index(target: Any) -> Any:
        if not isinstance(target, int):
            return target
        return target + 5 if target >= idx_cat else target

    remapped_steps: list[dict[str, Any]] = []
    for step in steps:
        cloned = copy.deepcopy(step)
        if "next_step" in cloned:
            cloned["next_step"] = remap_index(cloned.get("next_step"))
        if isinstance(cloned.get("on_response"), dict):
            cloned["on_response"] = {k: remap_index(v) for k, v in cloned["on_response"].items()}
        if isinstance(cloned.get("branches"), dict):
            cloned["branches"] = {k: remap_index(v) for k, v in cloned["branches"].items()}
        remapped_steps.append(cloned)

    inserted_count = 5
    target_after_detail_remapped = remap_index(target_after_detail)
    categories_target_idx = idx_cat + inserted_count
    for step in remapped_steps:
        for container_name in ("on_response", "branches"):
            mapping = step.get(container_name)
            if not isinstance(mapping, dict):
                continue
            for key, value in list(mapping.items()):
                if (
                    isinstance(key, str)
                    and key.strip().lower() in _CATALOG_ROUTE_KEYS
                    and isinstance(value, int)
                    and value == categories_target_idx
                ):
                    mapping[key] = idx_cat

    base_categories_cfg = remapped_steps[idx_cat].get("config") or {}
    show_only_active = _to_bool(base_categories_cfg.get("show_only_active"), default=True)
    page_size = _to_page_size(base_categories_cfg.get("page_size"), default=8)

    hub_step = {
        "type": "send_buttons",
        "config": {
            "text": "No catálogo você quer:",
            "buttons": [
                {"id": "categories", "title": "Ver categorias"},
                {"id": "promotions", "title": "Ver promoções"},
                {"id": "payment", "title": "Método de pagamento"},
            ],
        },
        "on_response": {
            "categories": categories_target_idx,
            "promotions": idx_cat + 1,
            "payment": idx_cat + 4,
        },
        "next_step": categories_target_idx,
    }
    promo_categories_step = {
        "type": "send_catalog",
        "config": {
            "view": "categories",
            "interactive": True,
            "variable": "promo_category",
            "page_size": page_size,
            "show_only_active": show_only_active,
            "promotions_only": True,
        },
        "next_step": idx_cat + 2,
    }
    promo_products_step = {
        "type": "send_catalog",
        "config": {
            "view": "products",
            "interactive": True,
            "category_from": "promo_category",
            "variable": "promo_product_id",
            "page_size": page_size,
            "show_only_active": show_only_active,
            "promotions_only": True,
        },
        "next_step": idx_cat + 3,
    }
    promo_detail_step = {
        "type": "send_catalog",
        "config": {
            "view": "product_detail",
            "product_from": "promo_product_id",
            "show_only_active": show_only_active,
            "promotions_only": True,
        },
        "next_step": target_after_detail_remapped,
    }
    payment_step = {
        "type": "send_message",
        "config": {"text": "Formas de pagamento: PIX, cartão de crédito e cartão de débito 💳"},
        "next_step": target_after_detail_remapped,
    }

    rebuilt = (
        remapped_steps[:idx_cat]
        + [hub_step, promo_categories_step, promo_products_step, promo_detail_step, payment_step]
        + remapped_steps[idx_cat:]
    )
    return rebuilt, True


@router.get("", response_model=list[FlowResponse])
async def list_flows(
    db: Session = Depends(get_db),
    company_id: str = Depends(get_company_id_from_user),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
):
    flows = db.query(AutomationFlow).filter(AutomationFlow.company_id == company_id).offset(skip).limit(limit).all()
    return flows


@router.post("", response_model=FlowResponse, status_code=201)
async def create_flow(
    request: CreateFlowRequest,
    db: Session = Depends(get_db),
    company_id: str = Depends(get_company_id_from_user),
):
    validate_flow_steps_strict(request.steps)
    flow = AutomationFlow(
        id=_uuid.uuid4(),
        company_id=company_id,
        name=request.name,
        description=request.description,
        trigger_keywords=request.trigger_keywords,
        steps=request.steps,
        status=_normalize_flow_status(request.status),
    )
    db.add(flow)
    db.commit()
    db.refresh(flow)
    return flow


@router.get("/{flow_id}", response_model=FlowResponse)
async def get_flow(
    flow_id: str,
    db: Session = Depends(get_db),
    company_id: str = Depends(get_company_id_from_user),
):
    flow_uuid = _parse_flow_uuid(flow_id)
    flow = (
        db.query(AutomationFlow)
        .filter(
            AutomationFlow.id == flow_uuid,
            AutomationFlow.company_id == company_id,
        )
        .first()
    )
    if not flow:
        raise NotFoundError("Flow not found")
    return flow


@router.patch("/{flow_id}", response_model=FlowResponse)
async def update_flow(
    flow_id: str,
    request: CreateFlowRequest,
    db: Session = Depends(get_db),
    company_id: str = Depends(get_company_id_from_user),
):
    flow_uuid = _parse_flow_uuid(flow_id)
    flow = (
        db.query(AutomationFlow)
        .filter(
            AutomationFlow.id == flow_uuid,
            AutomationFlow.company_id == company_id,
        )
        .first()
    )
    if not flow:
        raise NotFoundError("Flow not found")
    validate_flow_steps_strict(request.steps)
    flow.name = request.name
    flow.description = request.description
    flow.trigger_keywords = request.trigger_keywords
    flow.steps = request.steps
    flow.status = _normalize_flow_status(request.status)
    db.commit()
    db.refresh(flow)
    return flow


@router.delete("/{flow_id}", status_code=204)
async def delete_flow(
    flow_id: str,
    db: Session = Depends(get_db),
    company_id: str = Depends(get_company_id_from_user),
):
    flow_uuid = _parse_flow_uuid(flow_id)
    flow = (
        db.query(AutomationFlow)
        .filter(
            AutomationFlow.id == flow_uuid,
            AutomationFlow.company_id == company_id,
        )
        .first()
    )
    if not flow:
        raise NotFoundError("Flow not found")
    db.delete(flow)
    db.commit()


@router.post("/migrations/catalog-guided", response_model=CatalogLegacyMigrationResponse)
async def migrate_legacy_catalog_flows(
    dry_run: bool = Query(False),
    db: Session = Depends(get_db),
    company_id: str = Depends(get_company_id_from_user),
):
    flows = db.query(AutomationFlow).filter(AutomationFlow.company_id == company_id).all()

    scanned = len(flows)
    migrated = 0
    unchanged = 0
    failed = 0
    details: list[dict[str, Any]] = []

    for flow in flows:
        try:
            new_steps, changed = _migrate_catalog_steps(flow.steps or [])
            if not changed:
                unchanged += 1
                continue
            validate_flow_steps_strict(new_steps)
            if not dry_run:
                flow.steps = new_steps
            migrated += 1
            details.append(
                {
                    "flow_id": str(flow.id),
                    "name": flow.name,
                    "updated_steps": len(new_steps),
                    "dry_run": dry_run,
                }
            )
        except Exception as exc:  # pragma: no cover - defensive path
            failed += 1
            details.append(
                {
                    "flow_id": str(flow.id),
                    "name": flow.name,
                    "error": str(exc),
                }
            )

    if not dry_run:
        db.commit()
    return CatalogLegacyMigrationResponse(
        scanned=scanned,
        migrated=migrated,
        unchanged=unchanged,
        failed=failed,
        dry_run=dry_run,
        details=details,
    )
