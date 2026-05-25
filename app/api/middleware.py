from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import clear_log_context, set_log_context

logger = logging.getLogger(__name__)


def register_middlewares(app: FastAPI) -> None:
    settings = get_settings()

    # -- CORS --
    origins: list[str] = []
    if settings.cors_allowed_origins:
        origins = [o.strip() for o in settings.cors_allowed_origins.split(",") if o.strip()]
    if not origins:
        if settings.environment == "dev":
            origins = ["http://localhost:3000", "http://localhost:8000"]
        else:
            logger.warning("CORS_ALLOWED_ORIGINS not configured!")

    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
            allow_headers=[
                "Authorization",
                "Content-Type",
                settings.request_id_header,
                settings.company_id_header,
                "X-Admin-Mode-Token",
            ],
            allow_credentials=True,
            max_age=600,
        )

    # -- Request context middleware --
    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id_header = settings.request_id_header
        company_header = settings.company_id_header
        max_body_bytes = 1_048_576  # 1MB

        request_id = request.headers.get(request_id_header) or str(uuid.uuid4())
        company_id = request.headers.get(company_header)
        set_log_context(request_id=request_id, company_id=company_id)
        request.state.request_id = request_id

        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > max_body_bytes:
                    from app.core.errors import AppError

                    raise AppError(
                        message="Payload too large",
                        code="payload_too_large",
                        status_code=413,
                    )
            except ValueError:
                # Invalid header: let downstream validation handle it.
                pass

        start = time.perf_counter()
        response = None
        try:
            response = await call_next(request)
            # Security headers
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
            if settings.environment not in ("dev", "test"):
                response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
            return response
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            status_code = getattr(response, "status_code", 500)
            logger.info(
                "request_completed",
                extra={
                    "event": "request_completed",
                    "path": request.url.path,
                    "method": request.method,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            if response is not None:
                response.headers[request_id_header] = request_id
            clear_log_context()
