from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.dependencies import get_company_id_from_user, get_current_user, get_db
from app.core.security import sanitize_csv_field
from app.domain.models import Channel, Lead

router = APIRouter(
    prefix="/admin/leads",
    tags=["admin", "leads"],
    dependencies=[Depends(get_current_user)],
)


class LeadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: str
    channel: str
    contact_id: str
    name: str | None
    email: str | None
    phone: str | None
    interest: str | None
    source_flow: str | None
    tags: list[str]
    extra_data: dict[str, Any]
    created_at: str

    @classmethod
    def from_orm_model(cls, item: Lead) -> LeadResponse:
        return cls(
            id=item.id,
            company_id=item.company_id,
            channel=item.channel.value if item.channel else "",
            contact_id=item.contact_id,
            name=item.name,
            email=item.email,
            phone=item.phone,
            interest=item.interest,
            source_flow=item.source_flow,
            tags=item.tags or [],
            extra_data=item.extra_data or {},
            created_at=item.created_at.isoformat() if item.created_at else "",
        )


class LeadCreateRequest(BaseModel):
    channel: Literal["whatsapp", "instagram"]
    contact_id: str = Field(min_length=1, max_length=128)
    name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=50)
    interest: str | None = Field(default=None, max_length=255)
    source_flow: str | None = Field(default=None, max_length=200)
    tags: list[str] = Field(default_factory=list)


@router.get("", response_model=list[LeadResponse])
def list_leads(
    channel: Literal["whatsapp", "instagram"] | None = Query(default=None),
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> list[LeadResponse]:
    query = db.query(Lead).filter(Lead.company_id == company_id)
    if channel:
        query = query.filter(Lead.channel == Channel(channel))
    items = query.order_by(Lead.created_at.desc()).all()
    return [LeadResponse.from_orm_model(item) for item in items]


@router.post("", response_model=LeadResponse, status_code=status.HTTP_201_CREATED)
def create_lead(
    payload: LeadCreateRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> LeadResponse:
    lead = Lead(
        company_id=company_id,
        channel=Channel(payload.channel),
        contact_id=payload.contact_id.strip(),
        name=(payload.name or "").strip() or None,
        email=(payload.email or "").strip() or None,
        phone=(payload.phone or "").strip() or None,
        interest=(payload.interest or "").strip() or None,
        source_flow=(payload.source_flow or "").strip() or None,
        tags=payload.tags,
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return LeadResponse.from_orm_model(lead)


@router.delete("/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lead(
    lead_id: uuid.UUID,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> None:
    item = db.query(Lead).filter(Lead.company_id == company_id, Lead.id == lead_id).first()
    if item is None:
        from app.core.errors import NotFoundError

        raise NotFoundError(message="Lead not found", code="lead_not_found")
    db.delete(item)
    db.commit()


@router.get("/export")
def export_leads_csv(
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    items = db.query(Lead).filter(Lead.company_id == company_id).order_by(Lead.created_at.desc()).all()
    s = sanitize_csv_field
    csv_lines = ["Nome,Email,Telefone,Canal,Contato,Interesse,Tags,Data"]
    for item in items:
        tags_str = "; ".join(item.tags or [])
        csv_lines.append(
            f'"{s(item.name or "")}","{s(item.email or "")}","{s(item.phone or "")}",'
            f'"{s(item.channel.value if item.channel else "")}","{s(item.contact_id)}",'
            f'"{s(item.interest or "")}","{s(tags_str)}",'
            f'"{item.created_at.isoformat() if item.created_at else ""}"'
        )
    return PlainTextResponse("\n".join(csv_lines), media_type="text/csv")
