from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.dependencies import get_company_id_from_user, get_current_user, get_db, require_admin_mode
from app.services.blueprints.service import BlueprintService
from app.services.h7_monitor_service import H7MonitorService

router = APIRouter(
    prefix="/admin/blueprints",
    tags=["blueprints"],
    dependencies=[Depends(get_current_user), Depends(require_admin_mode)],
)


# ── Request / Response Schemas ──────────────────────────────────────


class GenerateRequest(BaseModel):
    niche: str = Field(default="clothing_store", max_length=50)


class TemplateBlueprint(BaseModel):
    key: str
    name: str
    match_mode: str = "contains"
    match_value: str
    response_text: str
    channel: str | None = None
    priority: int = 100
    is_active: bool = True


class FlowBlueprint(BaseModel):
    name: str
    description: str = ""
    trigger_keywords: list[str] = Field(default_factory=list)
    steps: list[dict[str, Any]] = Field(default_factory=list)
    status: str = "draft"


class ProductBlueprint(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    price: str = Field(min_length=1, max_length=50)
    image_url: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, max_length=100)
    is_active: bool = True
    external_ref: str | None = Field(default=None, max_length=120)


class ApplyRequest(BaseModel):
    templates: list[TemplateBlueprint] = Field(default_factory=list)
    flows: list[FlowBlueprint] = Field(default_factory=list)
    products: list[ProductBlueprint] = Field(default_factory=list)
    upsert_catalog: bool = True


class SummaryResponse(BaseModel):
    template_count: int
    flow_count: int
    product_count: int = 0


class GenerateResponse(BaseModel):
    niche: str
    templates: list[dict[str, Any]]
    flows: list[dict[str, Any]]
    products: list[dict[str, Any]]
    json_final: dict[str, Any]
    summary: SummaryResponse


class ApplyResponse(BaseModel):
    applied: bool
    templates_applied: int
    flows_applied: int
    catalog_applied: int = 0
    templates: dict[str, int] | None = None
    flows: dict[str, int] | None = None
    catalog: dict[str, int] | None = None


class ImportPreviewRequest(BaseModel):
    payload_text: str | None = None
    payload: dict[str, Any] | None = None


class ImportPreviewResponse(BaseModel):
    detected_format: str
    templates: list[dict[str, Any]]
    flows: list[dict[str, Any]]
    products: list[dict[str, Any]]
    summary: SummaryResponse
    warnings: list[str] = Field(default_factory=list)


class ImportApplyRequest(BaseModel):
    payload_text: str | None = None
    payload: dict[str, Any] | None = None
    upsert_flows: bool = True
    activate_flows: bool = True
    upsert_catalog: bool = True


class ExportLatestResponse(BaseModel):
    json_final: dict[str, Any]
    snapshot_version: int | None = None


# ── Endpoints ───────────────────────────────────────────────────────


@router.post("/generate", response_model=GenerateResponse)
async def generate_blueprint(
    request: GenerateRequest,
    db: Session = Depends(get_db),
    company_id: str = Depends(get_company_id_from_user),
):
    service = BlueprintService(db)
    return service.generate(niche=request.niche)


@router.post("/apply", response_model=ApplyResponse)
async def apply_blueprint(
    request: ApplyRequest,
    db: Session = Depends(get_db),
    company_id: str = Depends(get_company_id_from_user),
):
    service = BlueprintService(db)
    return service.apply(
        company_id=company_id,
        templates_data=[t.model_dump() for t in request.templates],
        flows_data=[f.model_dump() for f in request.flows],
        products_data=[p.model_dump() for p in request.products],
        upsert_catalog=request.upsert_catalog,
    )


@router.post("/import/preview", response_model=ImportPreviewResponse)
async def preview_imported_blueprint(
    request: ImportPreviewRequest,
    db: Session = Depends(get_db),
    company_id: str = Depends(get_company_id_from_user),
):
    del company_id  # multi-tenant check is enforced by dependency
    service = BlueprintService(db)
    return service.preview_import(
        payload_text=request.payload_text,
        payload=request.payload,
    )


@router.post("/import/apply", response_model=ApplyResponse)
async def apply_imported_blueprint(
    request: ImportApplyRequest,
    db: Session = Depends(get_db),
    company_id: str = Depends(get_company_id_from_user),
):
    service = BlueprintService(db)
    return service.apply_import(
        company_id=company_id,
        payload_text=request.payload_text,
        payload=request.payload,
        upsert_flows=request.upsert_flows,
        activate_flows=request.activate_flows,
        upsert_catalog=request.upsert_catalog,
    )


@router.get("/export/latest", response_model=ExportLatestResponse)
async def export_latest_blueprint_json(
    db: Session = Depends(get_db),
    company_id: str = Depends(get_company_id_from_user),
):
    monitor = H7MonitorService(db)
    snapshot = monitor.get_latest_snapshot(company_id=company_id)
    if snapshot is not None:
        return ExportLatestResponse(
            json_final=dict(snapshot.json_final or {}),
            snapshot_version=snapshot.version,
        )

    json_final = monitor.export_latest_json(company_id=company_id)
    new_snapshot = monitor.get_latest_snapshot(company_id=company_id)
    return ExportLatestResponse(
        json_final=json_final,
        snapshot_version=new_snapshot.version if new_snapshot else None,
    )
