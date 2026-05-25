from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.config import get_settings
from app.core.database import ping_db
from app.core.errors import AppError

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", summary="Liveness")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", summary="Readiness")
def readiness(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        ping_db(db)
    except Exception as exc:  # pragma: no cover - runtime infrastructure
        raise AppError(message="Database unavailable", code="db_unavailable", status_code=503) from exc
    settings = get_settings()
    return {"status": "ready", "version": settings.app_version}
