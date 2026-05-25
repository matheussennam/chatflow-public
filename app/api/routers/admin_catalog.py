from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_company_id_from_user,
    get_current_user,
    get_db,
    require_admin_mode,
)
from app.core.errors import ValidationAppError
from app.domain.models import CatalogItem
from app.services.h7_monitor_service import H7MonitorService

router = APIRouter(
    prefix="/admin/catalog",
    tags=["admin", "catalog"],
    dependencies=[Depends(get_current_user), Depends(require_admin_mode)],
)

_CATALOG_UPDATABLE = {"name", "description", "price", "image_url", "category", "is_active"}


class CatalogCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    price: str = Field(min_length=1, max_length=50)
    image_url: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, max_length=100)
    is_active: bool = True


class CatalogUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    price: str | None = Field(default=None, min_length=1, max_length=50)
    image_url: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


class CatalogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: str
    name: str
    description: str | None
    price: str
    image_url: str | None
    category: str | None
    is_active: bool
    created_at: str
    updated_at: str

    @classmethod
    def from_orm_model(cls, item: CatalogItem) -> CatalogResponse:
        return cls(
            id=item.id,
            company_id=item.company_id,
            name=item.name,
            description=item.description,
            price=item.price,
            image_url=item.image_url,
            category=item.category,
            is_active=item.is_active,
            created_at=item.created_at.isoformat() if item.created_at else "",
            updated_at=item.updated_at.isoformat() if item.updated_at else "",
        )


class CatalogH7SyncRequest(BaseModel):
    upsert: bool = True
    only_active: bool = True
    trigger: str = "manual"
    publish_mode: str = "auto_and_json"
    scope: str = "full"
    deactivate_missing: bool = True
    fail_safe_min_ratio: float = 0.5


class CatalogH7SyncResponse(BaseModel):
    run_id: str
    status: str
    published: bool
    snapshot_version: int | None = None
    next_run_at: str | None = None
    payload_hash: str | None = None
    scanned: int
    created: int
    updated: int
    deactivated: int = 0
    unchanged: int = 0
    skipped: int
    warnings: list[str] = Field(default_factory=list)
    categories_count: int
    products_count: int
    promo_detected_count: int = 0
    promo_rule_used: str = "sale_or_off"


class CatalogPurgeResponse(BaseModel):
    deleted: int


class CatalogBulkDeleteRequest(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1)


class CatalogBulkDeleteResponse(BaseModel):
    deleted_count: int


class H7SyncRunResponse(BaseModel):
    id: str
    company_id: str
    trigger: str
    publish_mode: str
    scope: str
    status: str
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: int | None = None
    scanned: int = 0
    created: int = 0
    updated: int = 0
    deactivated: int = 0
    unchanged: int = 0
    skipped: int = 0
    categories_count: int = 0
    products_count: int = 0
    promo_detected_count: int = 0
    warnings: list[str] = Field(default_factory=list)
    error_message: str | None = None
    snapshot_version: int | None = None
    payload_hash: str | None = None


class CatalogH7StatusResponse(BaseModel):
    last_run: H7SyncRunResponse | None = None
    next_run_at: str | None = None
    recent_failures: list[H7SyncRunResponse] = Field(default_factory=list)


class CatalogH7RollbackRequest(BaseModel):
    version: int | None = None


class CatalogH7RollbackResponse(BaseModel):
    restored_from_version: int
    restored_to_version: int
    run_id: str


def _catalog_is_promotion_item(item: CatalogItem) -> bool:
    category = str(item.category or "").lower()
    name = str(item.name or "").lower()
    metadata_json = dict(item.metadata_json or {})
    product_url = str(metadata_json.get("product_url") or "").lower()
    if "sale" in category:
        return True
    if re.search(r"(^|[^a-z0-9])off([^a-z0-9]|$)", name):
        return True
    return "/sale" in product_url or "-off" in product_url


@router.get("", response_model=list[CatalogResponse])
def list_catalog(
    category: str | None = Query(default=None),
    promotions_only: bool = Query(default=False),
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> list[CatalogResponse]:
    query = db.query(CatalogItem).filter(CatalogItem.company_id == company_id)
    if category:
        query = query.filter(CatalogItem.category == category)
    items = query.order_by(CatalogItem.category, CatalogItem.name).all()
    if promotions_only:
        items = [item for item in items if _catalog_is_promotion_item(item)]
    return [CatalogResponse.from_orm_model(item) for item in items]


@router.post("/sync/h7", response_model=CatalogH7SyncResponse)
def sync_h7_catalog(
    payload: CatalogH7SyncRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> CatalogH7SyncResponse:
    if payload.trigger not in {"manual", "scheduled"}:
        raise ValidationAppError(
            message="trigger deve ser manual ou scheduled",
            code="h7_sync_trigger_invalid",
        )
    if payload.publish_mode not in {"auto_and_json"}:
        raise ValidationAppError(
            message="publish_mode inválido. Use auto_and_json",
            code="h7_sync_publish_mode_invalid",
        )
    if payload.scope != "full":
        raise ValidationAppError(
            message="scope inválido. Use full",
            code="h7_sync_scope_invalid",
        )
    if payload.fail_safe_min_ratio <= 0 or payload.fail_safe_min_ratio > 1:
        raise ValidationAppError(
            message="fail_safe_min_ratio deve estar entre 0 e 1",
            code="h7_sync_fail_safe_ratio_invalid",
        )

    result = H7MonitorService(db).run_sync(
        company_id=company_id,
        trigger=payload.trigger,
        publish_mode=payload.publish_mode,
        scope=payload.scope,
        upsert=payload.upsert,
        only_active=payload.only_active,
        deactivate_missing=payload.deactivate_missing,
        fail_safe_min_ratio=payload.fail_safe_min_ratio,
    )
    return CatalogH7SyncResponse(
        run_id=result.run_id,
        status=result.status,
        published=result.published,
        snapshot_version=result.snapshot_version,
        next_run_at=result.next_run_at,
        payload_hash=result.payload_hash,
        scanned=result.counts.get("scanned", 0),
        created=result.counts.get("created", 0),
        updated=result.counts.get("updated", 0),
        deactivated=result.counts.get("deactivated", 0),
        unchanged=result.counts.get("unchanged", 0),
        skipped=result.counts.get("skipped", 0),
        categories_count=result.counts.get("categories_count", 0),
        products_count=result.counts.get("products_count", 0),
        promo_detected_count=result.counts.get("promo_detected_count", 0),
        promo_rule_used="sale_or_off",
        warnings=result.warnings,
    )


@router.get("/sync/h7/status", response_model=CatalogH7StatusResponse)
def get_h7_sync_status(
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> CatalogH7StatusResponse:
    status_data = H7MonitorService(db).status(company_id=company_id)
    last_run = status_data.get("last_run")
    recent_failures = status_data.get("recent_failures") or []
    return CatalogH7StatusResponse(
        last_run=H7SyncRunResponse(**last_run) if isinstance(last_run, dict) else None,
        next_run_at=status_data.get("next_run_at"),
        recent_failures=[H7SyncRunResponse(**item) for item in recent_failures if isinstance(item, dict)],
    )


@router.get("/sync/h7/runs", response_model=list[H7SyncRunResponse])
def list_h7_sync_runs(
    limit: int = Query(default=20, ge=1, le=100),
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> list[H7SyncRunResponse]:
    service = H7MonitorService(db)
    runs = service.list_runs(company_id=company_id, limit=limit)
    return [H7SyncRunResponse(**service.serialize_run(row)) for row in runs]


@router.post("/sync/h7/rollback", response_model=CatalogH7RollbackResponse)
def rollback_h7_sync(
    payload: CatalogH7RollbackRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> CatalogH7RollbackResponse:
    restored = H7MonitorService(db).rollback_to_snapshot(
        company_id=company_id,
        version=payload.version,
    )
    return CatalogH7RollbackResponse(**restored)


@router.post("", response_model=CatalogResponse, status_code=status.HTTP_201_CREATED)
def create_catalog_item(
    payload: CatalogCreateRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> CatalogResponse:
    item = CatalogItem(
        company_id=company_id,
        name=payload.name.strip(),
        description=(payload.description or "").strip() or None,
        price=payload.price.strip(),
        image_url=(payload.image_url or "").strip() or None,
        category=(payload.category or "").strip() or None,
        is_active=payload.is_active,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return CatalogResponse.from_orm_model(item)


@router.post("/bulk-delete", response_model=CatalogBulkDeleteResponse)
def bulk_delete_catalog(
    payload: CatalogBulkDeleteRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> CatalogBulkDeleteResponse:
    deleted = (
        db.query(CatalogItem)
        .filter(
            CatalogItem.company_id == company_id,
            CatalogItem.id.in_(payload.ids),
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    return CatalogBulkDeleteResponse(deleted_count=deleted)


@router.patch("/{item_id}", response_model=CatalogResponse)
def update_catalog_item(
    item_id: uuid.UUID,
    payload: CatalogUpdateRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> CatalogResponse:
    item = (
        db.query(CatalogItem)
        .filter(
            CatalogItem.company_id == company_id,
            CatalogItem.id == item_id,
        )
        .first()
    )
    if item is None:
        from app.core.errors import NotFoundError

        raise NotFoundError(message="Catalog item not found", code="catalog_not_found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key in _CATALOG_UPDATABLE:
            setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return CatalogResponse.from_orm_model(item)


@router.delete("/purge-all", response_model=CatalogPurgeResponse)
def purge_all_catalog(
    confirm: str = Query(default="", description="Use EXCLUIR CATALOGO para confirmar"),
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> CatalogPurgeResponse:
    if str(confirm).strip().upper() != "EXCLUIR CATALOGO":
        raise ValidationAppError(
            message="Confirmação inválida. Use confirm=EXCLUIR CATALOGO.",
            code="catalog_purge_confirmation_required",
        )

    deleted = db.query(CatalogItem).filter(CatalogItem.company_id == company_id).delete(synchronize_session=False)
    db.commit()
    return CatalogPurgeResponse(deleted=deleted)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_catalog_item(
    item_id: uuid.UUID,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> None:
    item = (
        db.query(CatalogItem)
        .filter(
            CatalogItem.company_id == company_id,
            CatalogItem.id == item_id,
        )
        .first()
    )
    if item is None:
        from app.core.errors import NotFoundError

        raise NotFoundError(message="Catalog item not found", code="catalog_not_found")
    db.delete(item)
    db.commit()
