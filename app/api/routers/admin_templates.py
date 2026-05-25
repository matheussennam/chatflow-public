from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies import (
    get_company_id_from_user,
    get_current_user,
    get_template_router_service,
    require_admin_mode,
)
from app.domain.models import Channel, Template
from app.services.template_router_service import TemplateCreateInput, TemplateRouterService

router = APIRouter(
    prefix="/admin/templates",
    tags=["admin", "templates"],
    dependencies=[Depends(get_current_user), Depends(require_admin_mode)],
)


class TemplateCreateRequest(BaseModel):
    key: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=150)
    channel: Literal["whatsapp", "instagram"] | None = None
    match_mode: Literal["contains", "exact", "starts_with"] = "contains"
    match_value: str = Field(min_length=1, max_length=255)
    response_text: str = Field(min_length=1)
    priority: int = Field(default=100, ge=0, le=10000)
    is_active: bool = True


class TemplateUpdateRequest(BaseModel):
    key: str | None = Field(default=None, min_length=1, max_length=100)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    channel: Literal["whatsapp", "instagram"] | None = None
    match_mode: Literal["contains", "exact", "starts_with"] | None = None
    match_value: str | None = Field(default=None, min_length=1, max_length=255)
    response_text: str | None = Field(default=None, min_length=1)
    priority: int | None = Field(default=None, ge=0, le=10000)
    is_active: bool | None = None


class TemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: str
    key: str
    name: str
    channel: Channel | None
    match_mode: str
    match_value: str
    response_text: str
    priority: int
    is_active: bool

    @classmethod
    def from_orm_model(cls, item: Template) -> TemplateResponse:
        return cls(
            id=item.id,
            company_id=item.company_id,
            key=item.key,
            name=item.name,
            channel=item.channel,
            match_mode=item.match_mode.value,
            match_value=item.match_value,
            response_text=item.response_text,
            priority=item.priority,
            is_active=item.is_active,
        )


class BulkDeleteRequest(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1)


class BulkDeleteResponse(BaseModel):
    deleted_count: int


@router.get("", response_model=list[TemplateResponse])
def list_templates(
    channel: Literal["whatsapp", "instagram"] | None = Query(default=None),
    company_id: str = Depends(get_company_id_from_user),
    service: TemplateRouterService = Depends(get_template_router_service),
) -> list[TemplateResponse]:
    channel_enum = Channel(channel) if channel else None
    items = service.list_templates(company_id=company_id, channel=channel_enum)
    return [TemplateResponse.from_orm_model(item) for item in items]


@router.post("", response_model=TemplateResponse, status_code=status.HTTP_201_CREATED)
def create_template(
    payload: TemplateCreateRequest,
    company_id: str = Depends(get_company_id_from_user),
    service: TemplateRouterService = Depends(get_template_router_service),
) -> TemplateResponse:
    item = service.create_template(
        company_id=company_id,
        payload=TemplateCreateInput(
            key=payload.key,
            name=payload.name,
            channel=Channel(payload.channel) if payload.channel else None,
            match_mode=payload.match_mode,
            match_value=payload.match_value,
            response_text=payload.response_text,
            priority=payload.priority,
            is_active=payload.is_active,
        ),
    )
    return TemplateResponse.from_orm_model(item)


@router.post("/bulk-delete", response_model=BulkDeleteResponse)
def bulk_delete_templates(
    payload: BulkDeleteRequest,
    company_id: str = Depends(get_company_id_from_user),
    service: TemplateRouterService = Depends(get_template_router_service),
) -> BulkDeleteResponse:
    deleted = service.delete_templates(company_id=company_id, template_ids=payload.ids)
    return BulkDeleteResponse(deleted_count=deleted)


@router.get("/{template_id}", response_model=TemplateResponse)
def get_template(
    template_id: uuid.UUID,
    company_id: str = Depends(get_company_id_from_user),
    service: TemplateRouterService = Depends(get_template_router_service),
) -> TemplateResponse:
    item = service.get_template(company_id=company_id, template_id=template_id)
    return TemplateResponse.from_orm_model(item)


@router.patch("/{template_id}", response_model=TemplateResponse)
def update_template(
    template_id: uuid.UUID,
    payload: TemplateUpdateRequest,
    company_id: str = Depends(get_company_id_from_user),
    service: TemplateRouterService = Depends(get_template_router_service),
) -> TemplateResponse:
    updates = payload.model_dump(exclude_unset=True)
    if "channel" in updates:
        updates["channel"] = Channel(updates["channel"]) if updates["channel"] else None
    item = service.update_template(company_id=company_id, template_id=template_id, updates=updates)
    return TemplateResponse.from_orm_model(item)


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(
    template_id: uuid.UUID,
    company_id: str = Depends(get_company_id_from_user),
    service: TemplateRouterService = Depends(get_template_router_service),
) -> None:
    service.delete_template(company_id=company_id, template_id=template_id)
