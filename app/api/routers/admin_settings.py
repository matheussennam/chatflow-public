from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import (
    create_admin_mode_token,
    get_admin_mode_payload,
    get_company_id_from_user,
    get_current_user,
    get_db,
    require_admin_mode,
)
from app.core.errors import ConflictError, ForbiddenError, ValidationAppError
from app.core.security import AuthRateLimiter
from app.domain.models import User
from app.repositories.settings_repository import SettingsRepository
from app.services.auth_service import AuthService
from app.services.h7_monitor_service import H7MonitorService

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin/settings",
    tags=["admin", "settings"],
    dependencies=[Depends(get_current_user)],
)


class SettingResponse(BaseModel):
    key: str
    value: Any


class SettingUpsertRequest(BaseModel):
    value: Any

    @model_validator(mode="after")
    def validate_value_size(self) -> SettingUpsertRequest:
        serialized = json.dumps(self.value, ensure_ascii=False, default=str)
        if len(serialized.encode("utf-8")) > 65_536:
            raise ValueError("Setting value exceeds 64KB limit")
        return self


class AdminModeStatusResponse(BaseModel):
    admin_mode_configured: bool
    admin_mode_unlocked: bool


class AdminModeSetupRequest(BaseModel):
    password: str = Field(min_length=8, max_length=128)
    current_password: str | None = Field(default=None, min_length=8, max_length=128)


class AdminModeUnlockRequest(BaseModel):
    password: str = Field(min_length=8, max_length=128)


class AdminModeUnlockResponse(BaseModel):
    admin_mode_token: str
    expires_in_seconds: int
    admin_mode_configured: bool


class AdminModeSetupResponse(BaseModel):
    admin_mode_configured: bool
    updated: bool


class AdminModeLockResponse(BaseModel):
    locked: bool


class H7MonitorRunSummary(BaseModel):
    id: str
    status: str
    started_at: str | None = None
    finished_at: str | None = None
    scanned: int = 0
    created: int = 0
    updated: int = 0
    deactivated: int = 0
    unchanged: int = 0
    skipped: int = 0
    products_count: int = 0
    promo_detected_count: int = 0
    warnings: list[str] = Field(default_factory=list)


class H7MonitorStatusSimpleResponse(BaseModel):
    last_run: H7MonitorRunSummary | None = None
    next_run_at: str | None = None
    recent_failures_count: int = 0


_admin_unlock_limiter = AuthRateLimiter(window_seconds=300, max_attempts=5)

ADMIN_MODE_PASSWORD_KEY = "admin_mode_password_hash"
ADMIN_MODE_CONFIGURED_KEY = "admin_mode_configured"
SENSITIVE_SETTING_KEYS = {ADMIN_MODE_PASSWORD_KEY}


def _read_admin_hash(repo: SettingsRepository, *, company_id: str) -> str | None:
    current = repo.get(company_id=company_id, key=ADMIN_MODE_PASSWORD_KEY)
    if current is None:
        return None
    value = current.value
    if not isinstance(value, str):
        return None
    return value.strip() or None


@router.get("", response_model=list[SettingResponse])
def list_settings(
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> list[SettingResponse]:
    repo = SettingsRepository(db)
    items = repo.list_by_company(company_id=company_id)
    return [SettingResponse(key=item.key, value=item.value) for item in items if item.key not in SENSITIVE_SETTING_KEYS]


@router.get("/admin-mode/status", response_model=AdminModeStatusResponse)
def admin_mode_status(
    request: Request,
    user: User = Depends(get_current_user),
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> AdminModeStatusResponse:
    repo = SettingsRepository(db)
    configured = _read_admin_hash(repo, company_id=company_id) is not None
    unlocked = get_admin_mode_payload(request, user) is not None
    return AdminModeStatusResponse(
        admin_mode_configured=configured,
        admin_mode_unlocked=unlocked,
    )


@router.post("/admin-mode/setup", response_model=AdminModeSetupResponse)
def admin_mode_setup(
    payload: AdminModeSetupRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> AdminModeSetupResponse:
    repo = SettingsRepository(db)
    auth = AuthService(db)
    current_hash = _read_admin_hash(repo, company_id=company_id)

    if current_hash:
        if not payload.current_password:
            raise ForbiddenError(
                message="Senha admin atual obrigatoria para alterar.",
                code="admin_mode_current_password_required",
            )
        if not auth.verify_password(payload.current_password, current_hash):
            raise ForbiddenError(
                message="Senha admin atual incorreta.",
                code="admin_mode_invalid_password",
            )

    new_hash = auth.hash_password(payload.password)
    repo.upsert(company_id=company_id, key=ADMIN_MODE_PASSWORD_KEY, value=new_hash)
    repo.upsert(company_id=company_id, key=ADMIN_MODE_CONFIGURED_KEY, value=True)
    db.commit()

    return AdminModeSetupResponse(admin_mode_configured=True, updated=current_hash is not None)


@router.post("/admin-mode/unlock", response_model=AdminModeUnlockResponse)
def admin_mode_unlock(
    payload: AdminModeUnlockRequest,
    user: User = Depends(get_current_user),
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> AdminModeUnlockResponse:
    rate_key = f"admin_unlock:{company_id}:{user.id}"
    if not _admin_unlock_limiter.allow(rate_key):
        raise ForbiddenError(
            message="Muitas tentativas. Aguarde alguns minutos.",
            code="admin_mode_rate_limited",
        )
    repo = SettingsRepository(db)
    auth = AuthService(db)
    current_hash = _read_admin_hash(repo, company_id=company_id)
    if not current_hash:
        raise ValidationAppError(
            message="Modo admin nao configurado. Cadastre a senha primeiro.",
            code="admin_mode_not_configured",
        )
    if not auth.verify_password(payload.password, current_hash):
        raise ForbiddenError(
            message="Senha admin incorreta.",
            code="admin_mode_invalid_password",
        )

    token = create_admin_mode_token(user=user)
    return AdminModeUnlockResponse(
        admin_mode_token=token,
        expires_in_seconds=12 * 60 * 60,
        admin_mode_configured=True,
    )


@router.post("/admin-mode/lock", response_model=AdminModeLockResponse)
def admin_mode_lock() -> AdminModeLockResponse:
    return AdminModeLockResponse(locked=True)


@router.get("/h7-monitor/status", response_model=H7MonitorStatusSimpleResponse)
def h7_monitor_status(
    _admin_mode: None = Depends(require_admin_mode),
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> H7MonitorStatusSimpleResponse:
    try:
        data = H7MonitorService(db).status(company_id=company_id)
    except Exception:
        logger.exception(
            "h7_monitor_status_failed",
            extra={"event": "h7_monitor_status_failed", "company_id": company_id},
        )
        return H7MonitorStatusSimpleResponse(
            last_run=None,
            next_run_at=None,
            recent_failures_count=0,
        )

    last_run_data = data.get("last_run")
    last_run = H7MonitorRunSummary(**last_run_data) if isinstance(last_run_data, dict) else None
    recent_failures = data.get("recent_failures") or []
    return H7MonitorStatusSimpleResponse(
        last_run=last_run,
        next_run_at=data.get("next_run_at"),
        recent_failures_count=len(recent_failures),
    )


@router.put("/{key}", response_model=SettingResponse, status_code=status.HTTP_200_OK)
def upsert_setting(
    key: str,
    payload: SettingUpsertRequest,
    company_id: str = Depends(get_company_id_from_user),
    db: Session = Depends(get_db),
) -> SettingResponse:
    if key in SENSITIVE_SETTING_KEYS or key == ADMIN_MODE_CONFIGURED_KEY:
        raise ForbiddenError(
            message="Use os endpoints de admin-mode para esse ajuste.",
            code="admin_mode_key_protected",
        )

    repo = SettingsRepository(db)
    try:
        item = repo.upsert(company_id=company_id, key=key, value=payload.value)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(message="Setting conflict", code="setting_conflict") from exc

    logger.info(
        "setting_upserted",
        extra={"event": "setting_upserted", "company_id": company_id},
    )
    return SettingResponse(key=item.key, value=item.value)
