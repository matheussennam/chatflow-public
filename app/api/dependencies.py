from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db_session
from app.core.errors import ForbiddenError, UnauthorizedError, ValidationAppError
from app.domain.models import User
from app.integrations.instagram_client import InstagramClient
from app.integrations.whatsapp_client import WhatsAppClient
from app.services.admin_message_service import AdminMessageService
from app.services.handoff_service import HandoffService
from app.services.inbound_message_service import InboundMessageService
from app.services.template_router_service import TemplateRouterService

bearer_scheme = HTTPBearer(auto_error=False)
ADMIN_MODE_TOKEN_TYPE = "admin_mode"
ADMIN_MODE_HEADER = "X-Admin-Mode-Token"
ADMIN_MODE_TOKEN_TTL_HOURS = 12


def get_db() -> Generator[Session, None, None]:
    yield from get_db_session()


# ── JWT Auth ──


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Extract user from JWT Bearer token."""
    token = None
    if credentials and credentials.scheme.lower() == "bearer":
        token = credentials.credentials

    # Fallback: check Authorization header directly
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header.split(" ", 1)[1].strip()

    if not token:
        raise UnauthorizedError(message="Authentication required", code="auth_required")

    try:
        from app.services.auth_service import AuthService

        service = AuthService(db)
        payload = service.decode_token(token)
        user = service.get_user_by_id(uuid.UUID(payload["sub"]))
        if not user or not user.is_active:
            raise UnauthorizedError(message="Invalid credentials", code="invalid_auth")
        return user
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError(message="Invalid credentials", code="invalid_auth") from exc
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise UnauthorizedError(message="Invalid credentials", code="invalid_auth") from exc


def get_company_id_from_user(user: User = Depends(get_current_user)) -> str:
    """Derive company_id from authenticated user."""
    return user.company_id


def create_admin_mode_token(*, user: User) -> str:
    settings = get_settings()
    payload = {
        "sub": str(user.id),
        "company_id": user.company_id,
        "type": ADMIN_MODE_TOKEN_TYPE,
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(hours=ADMIN_MODE_TOKEN_TTL_HOURS),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def _decode_admin_mode_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])


def get_admin_mode_payload(
    request: Request,
    user: User,
) -> dict | None:
    token = (request.headers.get(ADMIN_MODE_HEADER) or "").strip()
    if not token:
        return None
    try:
        payload = _decode_admin_mode_token(token)
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None
    if payload.get("type") != ADMIN_MODE_TOKEN_TYPE:
        return None
    if payload.get("company_id") != user.company_id:
        return None
    if payload.get("sub") != str(user.id):
        return None
    return payload


def require_admin_mode(
    request: Request,
    user: User = Depends(get_current_user),
) -> None:
    payload = get_admin_mode_payload(request, user)
    if payload is None:
        raise ForbiddenError(
            message="Admin mode required. Unlock in Configuracoes.",
            code="admin_mode_required",
        )


# ── Legacy (kept for webhook routes that don't need user auth) ──


def get_company_id(request: Request) -> str:
    settings = get_settings()
    raw_header = request.headers.get(settings.company_id_header)
    if raw_header and raw_header.strip():
        return raw_header.strip()
    if settings.default_company_id:
        return settings.default_company_id
    raise ValidationAppError(
        message=f"{settings.company_id_header} header is required",
        code="missing_company_id",
    )


# ── Integration clients ──


def get_whatsapp_client() -> WhatsAppClient:
    return WhatsAppClient(get_settings())


def get_instagram_client() -> InstagramClient:
    return InstagramClient(get_settings())


def get_template_router_service(db: Session = Depends(get_db)) -> TemplateRouterService:
    return TemplateRouterService(db)


def get_handoff_service(db: Session = Depends(get_db)) -> HandoffService:
    return HandoffService(db)


def get_admin_message_service(
    db: Session = Depends(get_db),
    whatsapp_client: WhatsAppClient = Depends(get_whatsapp_client),
    instagram_client: InstagramClient = Depends(get_instagram_client),
) -> AdminMessageService:
    return AdminMessageService(
        session=db,
        whatsapp_client=whatsapp_client,
        instagram_client=instagram_client,
    )


def get_whatsapp_inbound_message_service(
    db: Session = Depends(get_db),
    client: WhatsAppClient = Depends(get_whatsapp_client),
) -> InboundMessageService:
    return InboundMessageService(
        session=db,
        template_router_service=TemplateRouterService(db),
        handoff_service=HandoffService(db),
        sender_client=client,
    )


def get_instagram_inbound_message_service(
    db: Session = Depends(get_db),
    client: InstagramClient = Depends(get_instagram_client),
) -> InboundMessageService:
    return InboundMessageService(
        session=db,
        template_router_service=TemplateRouterService(db),
        handoff_service=HandoffService(db),
        sender_client=client,
    )
