from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.dependencies import (
    get_admin_message_service,
    get_company_id_from_user,
    get_current_user,
    get_db,
    get_handoff_service,
)
from app.core.security import sanitize_csv_field
from app.domain.models import Channel, ConversationStatus
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.message_repository import MessageRepository
from app.services.admin_message_service import AdminMessageService
from app.services.handoff_service import HandoffService

router = APIRouter(
    prefix="/admin/conversations",
    tags=["admin", "conversations"],
    dependencies=[Depends(get_current_user)],
)


class ConversationSummaryResponse(BaseModel):
    id: uuid.UUID
    company_id: str
    channel: str
    external_contact_id: str
    status: str
    handoff_reason: str | None = None
    updated_at: datetime | None = None
    last_message_at: datetime | None = None
    last_message_text: str | None = None
    mode: str


class ConversationActionRequest(BaseModel):
    reason: str | None = None


class ConversationActionResponse(BaseModel):
    conversation_id: uuid.UUID
    status: str
    handoff_reason: str | None = None


class ManualMessageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class ManualMessageResponse(BaseModel):
    message_id: uuid.UUID


class ConversationMessageResponse(BaseModel):
    id: uuid.UUID
    direction: str
    text: str | None
    status: str
    template_key: str | None = None
    external_message_id: str | None = None
    created_at: datetime


@router.get("", response_model=list[ConversationSummaryResponse])
def list_conversations(
    status_filter: Literal["open", "handoff", "closed"] | None = Query(default=None, alias="status"),
    channel: Literal["whatsapp", "instagram"] | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> list[ConversationSummaryResponse]:
    repo = ConversationRepository(db)
    message_repo = MessageRepository(db)
    parsed_status = ConversationStatus(status_filter) if status_filter else None
    parsed_channel = Channel(channel) if channel else None
    items = repo.list_recent(
        company_id=company_id,
        limit=limit,
        status=parsed_status,
        channel=parsed_channel,
    )

    responses: list[ConversationSummaryResponse] = []
    for item in items:
        last_message = message_repo.get_last_message_for_conversation(
            company_id=company_id,
            conversation_id=item.id,
        )
        responses.append(
            ConversationSummaryResponse(
                id=item.id,
                company_id=item.company_id,
                channel=item.channel.value,
                external_contact_id=item.external_contact_id,
                status=item.status.value,
                handoff_reason=item.handoff_reason,
                updated_at=item.updated_at,
                last_message_at=item.last_message_at,
                last_message_text=last_message.text if last_message else None,
                mode="human" if item.status == ConversationStatus.HANDOFF else "bot",
            )
        )
    return responses


@router.delete("/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: uuid.UUID,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> Response:
    repo = ConversationRepository(db)
    conversation = repo.get_by_id(company_id=company_id, conversation_id=conversation_id)
    if not conversation:
        return Response(status_code=404)
    repo.delete(conversation)
    db.commit()
    return Response(status_code=204)


@router.get("/{conversation_id}/messages", response_model=list[ConversationMessageResponse])
def list_conversation_messages(
    conversation_id: uuid.UUID,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> list[ConversationMessageResponse]:
    repo = MessageRepository(db)
    messages = repo.list_by_conversation(company_id=company_id, conversation_id=conversation_id, limit=200)
    return [
        ConversationMessageResponse(
            id=item.id,
            direction=item.direction.value,
            text=item.text,
            status=item.status,
            template_key=item.template_key,
            external_message_id=item.external_message_id,
            created_at=item.created_at,
        )
        for item in messages
    ]


@router.post("/{conversation_id}/handoff", response_model=ConversationActionResponse)
def handoff_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationActionRequest,
    company_id: str = Depends(get_company_id_from_user),
    service: HandoffService = Depends(get_handoff_service),
) -> ConversationActionResponse:
    conversation = service.handoff_to_human(
        company_id=company_id,
        conversation_id=conversation_id,
        reason=payload.reason or "manual_handoff",
        triggered_by="admin_api",
    )
    return ConversationActionResponse(
        conversation_id=conversation.id,
        status=conversation.status.value,
        handoff_reason=conversation.handoff_reason,
    )


@router.post("/{conversation_id}/pause", response_model=ConversationActionResponse)
def pause_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationActionRequest,
    company_id: str = Depends(get_company_id_from_user),
    service: HandoffService = Depends(get_handoff_service),
) -> ConversationActionResponse:
    conversation = service.handoff_to_human(
        company_id=company_id,
        conversation_id=conversation_id,
        reason=payload.reason or "paused_by_admin",
        triggered_by="admin_api",
    )
    return ConversationActionResponse(
        conversation_id=conversation.id,
        status=conversation.status.value,
        handoff_reason=conversation.handoff_reason,
    )


@router.post("/{conversation_id}/resume", response_model=ConversationActionResponse)
def resume_conversation(
    conversation_id: uuid.UUID,
    payload: ConversationActionRequest,
    company_id: str = Depends(get_company_id_from_user),
    service: HandoffService = Depends(get_handoff_service),
) -> ConversationActionResponse:
    conversation = service.resume_automation(
        company_id=company_id,
        conversation_id=conversation_id,
        reason=payload.reason or "manual_resume",
    )
    return ConversationActionResponse(
        conversation_id=conversation.id,
        status=conversation.status.value,
        handoff_reason=conversation.handoff_reason,
    )


@router.post("/{conversation_id}/messages/manual", response_model=ManualMessageResponse)
async def send_manual_message(
    conversation_id: uuid.UUID,
    payload: ManualMessageRequest,
    company_id: str = Depends(get_company_id_from_user),
    service: AdminMessageService = Depends(get_admin_message_service),
) -> ManualMessageResponse:
    message_id = await service.send_manual_message(
        company_id=company_id,
        conversation_id=conversation_id,
        text=payload.text,
    )
    return ManualMessageResponse(message_id=message_id)


@router.get("/export")
def export_conversations(
    format: Literal["json", "csv"] = Query(default="json"),
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> Response:
    repo = ConversationRepository(db)
    message_repo = MessageRepository(db)
    items = repo.list_recent(company_id=company_id, limit=500)

    if format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "conversation_id",
                "contact_id",
                "channel",
                "status",
                "last_message_at",
                "last_message_text",
            ]
        )
        for item in items:
            last_message = message_repo.get_last_message_for_conversation(
                company_id=company_id,
                conversation_id=item.id,
            )
            writer.writerow(
                [
                    str(item.id),
                    sanitize_csv_field(item.external_contact_id),
                    item.channel.value,
                    item.status.value,
                    item.last_message_at.isoformat() if item.last_message_at else "",
                    sanitize_csv_field((last_message.text or "") if last_message else ""),
                ]
            )
        return Response(content=buffer.getvalue(), media_type="text/csv")

    payload = []
    for item in items:
        last_message = message_repo.get_last_message_for_conversation(
            company_id=company_id,
            conversation_id=item.id,
        )
        payload.append(
            {
                "conversation_id": str(item.id),
                "contact_id": item.external_contact_id,
                "channel": item.channel.value,
                "status": item.status.value,
                "last_message_at": item.last_message_at.isoformat() if item.last_message_at else None,
                "last_message_text": last_message.text if last_message else None,
            }
        )

    return JSONResponse(content=payload)
