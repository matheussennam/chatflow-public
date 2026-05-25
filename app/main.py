from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.api.middleware import register_middlewares
from app.api.routers import (
    admin_appointments,
    admin_auth,
    admin_automations,
    admin_blueprints,
    admin_catalog,
    admin_channels,
    admin_chat,
    admin_conversations,
    admin_coupons,
    admin_leads,
    admin_settings,
    admin_templates,
    billing,
    health,
    webhooks_instagram,
    webhooks_whatsapp,
)
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.errors import register_exception_handlers
from app.core.logging import setup_logging
from app.services.h7_monitor_service import H7MonitorScheduler

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    scheduler: H7MonitorScheduler | None = None
    logger.info(
        "application_started",
        extra={"event": "application_started", "company_id": settings.default_company_id},
    )
    should_start_scheduler = settings.environment != "test" and os.getenv("PYTEST_CURRENT_TEST") is None
    if should_start_scheduler:
        scheduler = H7MonitorScheduler(session_factory=get_session_factory(), interval_hours=6)
        scheduler.start()
    yield
    if scheduler is not None:
        await scheduler.stop()
    logger.info("application_stopped", extra={"event": "application_stopped"})


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)

    is_dev = settings.environment in ("dev", "test")
    app = FastAPI(
        title=settings.app_name,
        lifespan=lifespan,
        version="0.1.0",
        docs_url="/docs" if is_dev else None,
        redoc_url="/redoc" if is_dev else None,
    )

    register_middlewares(app)
    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(webhooks_whatsapp.router, prefix=settings.api_prefix)
    app.include_router(webhooks_instagram.router, prefix=settings.api_prefix)
    app.include_router(admin_auth.router, prefix=settings.api_prefix)
    app.include_router(billing.router, prefix=settings.api_prefix)
    app.include_router(admin_channels.router, prefix=settings.api_prefix)
    app.include_router(admin_chat.router, prefix=settings.api_prefix)
    app.include_router(admin_templates.router, prefix=settings.api_prefix)
    app.include_router(admin_conversations.router, prefix=settings.api_prefix)
    app.include_router(admin_settings.router, prefix=settings.api_prefix)
    app.include_router(admin_automations.router, prefix=settings.api_prefix)
    app.include_router(admin_blueprints.router, prefix=settings.api_prefix)
    app.include_router(admin_catalog.router, prefix=settings.api_prefix)
    app.include_router(admin_leads.router, prefix=settings.api_prefix)
    app.include_router(admin_appointments.router, prefix=settings.api_prefix)
    app.include_router(admin_coupons.router, prefix=settings.api_prefix)

    static_dir = Path(__file__).parent / "frontend"
    if static_dir.exists():
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="frontend")

    return app


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:create_app", host="127.0.0.1", port=8000, factory=True)
