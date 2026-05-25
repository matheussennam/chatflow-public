from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.dependencies import get_company_id_from_user, get_current_user, get_db
from app.domain.models import Coupon, CouponRedemption

router = APIRouter(
    prefix="/admin/coupons",
    tags=["admin", "coupons"],
    dependencies=[Depends(get_current_user)],
)


class CouponUsedByResponse(BaseModel):
    contact_id: str
    contact_name: str | None = None
    channel: str
    uses: int
    last_used_at: str

    @classmethod
    def from_row(cls, row: object) -> CouponUsedByResponse:
        channel_value = getattr(row, "channel", "")
        if hasattr(channel_value, "value"):
            channel_value = channel_value.value
        last_used_at = getattr(row, "last_used_at", None)
        return cls(
            contact_id=str(getattr(row, "contact_id", "") or ""),
            contact_name=(str(getattr(row, "contact_name", "")).strip() or None),
            channel=str(channel_value or ""),
            uses=int(getattr(row, "uses", 0) or 0),
            last_used_at=last_used_at.isoformat() if last_used_at else "",
        )


class CouponResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: str
    code: str
    description: str | None
    discount_percent: int | None
    discount_value: str | None
    coupon_type: str
    max_uses: int | None
    max_uses_per_contact: int | None
    current_uses: int
    valid_until: str | None
    is_active: bool
    created_at: str
    unique_contacts: int = 0
    last_used_at: str | None = None
    used_by: list[CouponUsedByResponse] = Field(default_factory=list)


class CouponResponseBuilder:
    @staticmethod
    def from_orm_model(
        item: Coupon,
        *,
        used_by: list[CouponUsedByResponse] | None = None,
        unique_contacts: int = 0,
        last_used_at: str | None = None,
    ) -> CouponResponse:
        return CouponResponse(
            id=item.id,
            company_id=item.company_id,
            code=item.code,
            description=item.description,
            discount_percent=item.discount_percent,
            discount_value=item.discount_value,
            coupon_type=(item.coupon_type or "geral"),
            max_uses=item.max_uses,
            max_uses_per_contact=item.max_uses_per_contact,
            current_uses=item.current_uses,
            valid_until=item.valid_until,
            is_active=item.is_active,
            created_at=item.created_at.isoformat() if item.created_at else "",
            unique_contacts=unique_contacts,
            last_used_at=last_used_at,
            used_by=used_by or [],
        )


class CouponCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=255)
    discount_percent: int | None = Field(default=None, ge=1, le=100)
    discount_value: str | None = Field(default=None, max_length=50)
    coupon_type: str = Field(default="geral", min_length=1, max_length=50)
    max_uses: int | None = Field(default=None, ge=1)
    max_uses_per_contact: int | None = Field(default=None, ge=1)
    valid_until: str | None = Field(default=None, max_length=10)
    is_active: bool = True


class CouponUpdateRequest(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = None
    discount_percent: int | None = Field(default=None, ge=1, le=100)
    discount_value: str | None = Field(default=None, max_length=50)
    coupon_type: str | None = Field(default=None, min_length=1, max_length=50)
    max_uses: int | None = Field(default=None, ge=1)
    max_uses_per_contact: int | None = Field(default=None, ge=1)
    valid_until: str | None = Field(default=None, max_length=10)
    is_active: bool | None = None


@router.get("", response_model=list[CouponResponse])
def list_coupons(
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> list[CouponResponse]:
    items = db.query(Coupon).filter(Coupon.company_id == company_id).order_by(Coupon.created_at.desc()).all()
    if not items:
        return []

    coupon_ids = [item.id for item in items]
    usage_rows = (
        db.query(
            CouponRedemption.coupon_id.label("coupon_id"),
            CouponRedemption.contact_id.label("contact_id"),
            CouponRedemption.channel.label("channel"),
            func.max(CouponRedemption.contact_name).label("contact_name"),
            func.count(CouponRedemption.id).label("uses"),
            func.max(CouponRedemption.created_at).label("last_used_at"),
        )
        .filter(
            CouponRedemption.company_id == company_id,
            CouponRedemption.coupon_id.in_(coupon_ids),
        )
        .group_by(
            CouponRedemption.coupon_id,
            CouponRedemption.contact_id,
            CouponRedemption.channel,
        )
        .order_by(func.max(CouponRedemption.created_at).desc())
        .all()
    )

    usage_map: dict[uuid.UUID, list[CouponUsedByResponse]] = {}
    last_used_map: dict[uuid.UUID, str | None] = {}
    for row in usage_rows:
        coupon_id = getattr(row, "coupon_id", None)
        if coupon_id is None:
            continue
        usage_item = CouponUsedByResponse.from_row(row)
        usage_map.setdefault(coupon_id, []).append(usage_item)
        if coupon_id not in last_used_map:
            last_used_map[coupon_id] = usage_item.last_used_at or None

    responses: list[CouponResponse] = []
    for item in items:
        used_by = usage_map.get(item.id, [])
        responses.append(
            CouponResponseBuilder.from_orm_model(
                item,
                used_by=used_by[:8],
                unique_contacts=len(used_by),
                last_used_at=last_used_map.get(item.id),
            )
        )
    return responses


@router.post("", response_model=CouponResponse, status_code=status.HTTP_201_CREATED)
def create_coupon(
    payload: CouponCreateRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> CouponResponse:
    coupon = Coupon(
        company_id=company_id,
        code=payload.code.strip().upper(),
        description=(payload.description or "").strip() or None,
        discount_percent=payload.discount_percent,
        discount_value=(payload.discount_value or "").strip() or None,
        coupon_type=(payload.coupon_type or "geral").strip().lower(),
        max_uses=payload.max_uses,
        max_uses_per_contact=payload.max_uses_per_contact,
        valid_until=(payload.valid_until or "").strip() or None,
        is_active=payload.is_active,
    )
    db.add(coupon)
    db.commit()
    db.refresh(coupon)
    return CouponResponseBuilder.from_orm_model(coupon)


@router.patch("/{coupon_id}", response_model=CouponResponse)
def update_coupon(
    coupon_id: uuid.UUID,
    payload: CouponUpdateRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> CouponResponse:
    item = (
        db.query(Coupon)
        .filter(
            Coupon.company_id == company_id,
            Coupon.id == coupon_id,
        )
        .first()
    )
    if item is None:
        from app.core.errors import NotFoundError

        raise NotFoundError(message="Coupon not found", code="coupon_not_found")
    update_data = payload.model_dump(exclude_unset=True)
    if "code" in update_data and update_data["code"]:
        update_data["code"] = update_data["code"].strip().upper()
    if "coupon_type" in update_data and update_data["coupon_type"]:
        update_data["coupon_type"] = update_data["coupon_type"].strip().lower()
    for key, value in update_data.items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return CouponResponseBuilder.from_orm_model(item)


@router.delete("/{coupon_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_coupon(
    coupon_id: uuid.UUID,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> None:
    item = (
        db.query(Coupon)
        .filter(
            Coupon.company_id == company_id,
            Coupon.id == coupon_id,
        )
        .first()
    )
    if item is None:
        from app.core.errors import NotFoundError

        raise NotFoundError(message="Coupon not found", code="coupon_not_found")
    db.delete(item)
    db.commit()
