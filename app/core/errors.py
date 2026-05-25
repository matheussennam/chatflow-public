from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette import status

from app.core.logging import get_log_context

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class AppError(Exception):
    message: str
    code: str = "app_error"
    status_code: int = status.HTTP_400_BAD_REQUEST
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        super().__init__(self.message)


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found", code: str = "not_found") -> None:
        super().__init__(message=message, code=code, status_code=status.HTTP_404_NOT_FOUND)


class ConflictError(AppError):
    def __init__(self, message: str = "Conflict", code: str = "conflict") -> None:
        super().__init__(message=message, code=code, status_code=status.HTTP_409_CONFLICT)


class UnauthorizedError(AppError):
    # 401 - authentication missing or invalid.
    def __init__(self, message: str = "Authentication required", code: str = "unauthorized") -> None:
        super().__init__(message=message, code=code, status_code=status.HTTP_401_UNAUTHORIZED)


class ForbiddenError(AppError):
    def __init__(self, message: str = "Forbidden", code: str = "forbidden") -> None:
        super().__init__(message=message, code=code, status_code=status.HTTP_403_FORBIDDEN)


class ValidationAppError(AppError):
    def __init__(self, message: str = "Validation error", code: str = "validation_error", **kwargs: Any) -> None:
        super().__init__(message=message, code=code, status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, **kwargs)


class IntegrationError(AppError):
    def __init__(self, message: str = "Integration error", code: str = "integration_error") -> None:
        super().__init__(message=message, code=code, status_code=status.HTTP_502_BAD_GATEWAY)


class EvolutionSendError(IntegrationError):
    def __init__(self, message: str = "Evolution send failed", code: str = "evolution_send_failed") -> None:
        super().__init__(message=message, code=code)


class InstagramSendError(IntegrationError):
    def __init__(self, message: str = "Instagram send failed", code: str = "instagram_send_failed") -> None:
        super().__init__(message=message, code=code)


class RateLimitError(AppError):
    def __init__(self, message: str = "Too many requests", code: str = "rate_limited") -> None:
        super().__init__(message=message, code=code, status_code=status.HTTP_429_TOO_MANY_REQUESTS)


def _error_payload(*, code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    request_id = get_log_context().get("request_id")
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        },
        "request_id": request_id,
    }


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        headers = {}
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            headers["WWW-Authenticate"] = "Bearer"
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(code=exc.code, message=exc.message, details=exc.details),
            headers=headers or None,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        safe_errors = jsonable_encoder(exc.errors())
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_payload(
                code="request_validation_error",
                message="Invalid request payload",
                details={"errors": safe_errors},
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unexpected_error",
            extra={"path": request.url.path, "method": request.method, "event": "unexpected_error"},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(code="internal_error", message="Internal server error"),
        )
