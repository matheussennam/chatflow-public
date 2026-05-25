from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.dependencies import get_company_id_from_user, get_current_user, get_db
from app.domain.models import Appointment, AppointmentStatus, Channel

router = APIRouter(
    prefix="/admin/appointments",
    tags=["admin", "appointments"],
    dependencies=[Depends(get_current_user)],
)


class AppointmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: str
    contact_id: str
    contact_name: str | None
    channel: str
    scheduled_date: str
    scheduled_time: str
    service: str | None
    notes: str | None
    status: str
    created_at: str

    @classmethod
    def from_orm_model(cls, item: Appointment) -> AppointmentResponse:
        return cls(
            id=item.id,
            company_id=item.company_id,
            contact_id=item.contact_id,
            contact_name=item.contact_name,
            channel=item.channel.value if item.channel else "",
            scheduled_date=item.scheduled_date,
            scheduled_time=item.scheduled_time,
            service=item.service,
            notes=item.notes,
            status=item.status.value if item.status else "pending",
            created_at=item.created_at.isoformat() if item.created_at else "",
        )


class AppointmentCreateRequest(BaseModel):
    contact_id: str = Field(min_length=1, max_length=128)
    contact_name: str | None = Field(default=None, max_length=200)
    channel: Literal["whatsapp", "instagram"]
    scheduled_date: str = Field(min_length=10, max_length=10)
    scheduled_time: str = Field(min_length=5, max_length=5)
    service: str | None = Field(default=None, max_length=200)
    notes: str | None = None


class AppointmentUpdateRequest(BaseModel):
    scheduled_date: str | None = Field(default=None, min_length=10, max_length=10)
    scheduled_time: str | None = Field(default=None, min_length=5, max_length=5)
    service: str | None = None
    notes: str | None = None
    status: Literal["pending", "confirmed", "cancelled", "completed"] | None = None


@router.get("", response_model=list[AppointmentResponse])
def list_appointments(
    status_filter: Literal["pending", "confirmed", "cancelled", "completed"] | None = Query(
        default=None, alias="status"
    ),
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> list[AppointmentResponse]:
    query = db.query(Appointment).filter(Appointment.company_id == company_id)
    if status_filter:
        query = query.filter(Appointment.status == AppointmentStatus(status_filter))
    items = query.order_by(Appointment.scheduled_date.desc(), Appointment.scheduled_time).all()
    return [AppointmentResponse.from_orm_model(item) for item in items]


@router.post("", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
def create_appointment(
    payload: AppointmentCreateRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> AppointmentResponse:
    appt = Appointment(
        company_id=company_id,
        contact_id=payload.contact_id.strip(),
        contact_name=(payload.contact_name or "").strip() or None,
        channel=Channel(payload.channel),
        scheduled_date=payload.scheduled_date,
        scheduled_time=payload.scheduled_time,
        service=(payload.service or "").strip() or None,
        notes=(payload.notes or "").strip() or None,
    )
    db.add(appt)
    db.commit()
    db.refresh(appt)
    return AppointmentResponse.from_orm_model(appt)


@router.patch("/{appt_id}", response_model=AppointmentResponse)
def update_appointment(
    appt_id: uuid.UUID,
    payload: AppointmentUpdateRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> AppointmentResponse:
    item = (
        db.query(Appointment)
        .filter(
            Appointment.company_id == company_id,
            Appointment.id == appt_id,
        )
        .first()
    )
    if item is None:
        from app.core.errors import NotFoundError

        raise NotFoundError(message="Appointment not found", code="appointment_not_found")
    update_data = payload.model_dump(exclude_unset=True)
    if "status" in update_data and update_data["status"]:
        update_data["status"] = AppointmentStatus(update_data["status"])
    for key, value in update_data.items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return AppointmentResponse.from_orm_model(item)


@router.delete("/{appt_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_appointment(
    appt_id: uuid.UUID,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> None:
    item = (
        db.query(Appointment)
        .filter(
            Appointment.company_id == company_id,
            Appointment.id == appt_id,
        )
        .first()
    )
    if item is None:
        from app.core.errors import NotFoundError

        raise NotFoundError(message="Appointment not found", code="appointment_not_found")
    db.delete(item)
    db.commit()
