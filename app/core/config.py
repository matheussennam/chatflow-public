from __future__ import annotations

import secrets
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "chatflow-backend"
    environment: str = "dev"
    app_version: str = "0.1.0"
    api_prefix: str = "/api/v1"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/chatflow"

    request_id_header: str = "X-Request-Id"
    company_id_header: str = "X-Company-Id"
    default_company_id: str = "demo-company"

    evolution_api_base_url: str | None = None
    evolution_api_token: str | None = None

    whatsapp_verify_token: str = "change-me-whatsapp"
    instagram_verify_token: str = "change-me-instagram"

    meta_api_base_url: str = "https://graph.facebook.com"
    meta_api_version: str = "v20.0"
    meta_app_secret: str | None = None
    whatsapp_access_token: str | None = None
    instagram_access_token: str | None = None

    rate_limit_window_seconds: int = 10
    rate_limit_max_per_contact: int = 5

    # JWT Auth
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440  # 24 hours

    # Stripe
    stripe_secret_key: str | None = None
    stripe_publishable_key: str | None = None
    stripe_webhook_secret: str | None = None
    stripe_price_starter: str | None = None
    stripe_price_pro: str | None = None
    stripe_price_business: str | None = None
    app_base_url: str = "http://localhost:8000"

    # CORS
    cors_allowed_origins: str = ""  # comma-separated

    # Flow engine
    flow_session_ttl_minutes: int = 30
    flow_default_delay_seconds: int = 2
    enable_interactive_messages: bool = True
    enable_flow_engine: bool = True
    whatsapp_hsm_namespace: str = ""

    # Auth rate limiting
    auth_rate_limit_window_seconds: int = 300
    auth_rate_limit_max_attempts: int = 10

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @model_validator(mode="after")
    def _validate_security(self) -> Settings:
        is_prod = self.environment not in ("dev", "test")

        # JWT secret must be set in production; auto-generate for dev
        if not self.jwt_secret_key:
            if is_prod:
                raise ValueError("JWT_SECRET_KEY must be explicitly set in production")
            self.jwt_secret_key = secrets.token_urlsafe(48)

        if is_prod and self.jwt_secret_key.startswith("change-me"):
            raise ValueError("JWT_SECRET_KEY still has default value - set a real secret")

        # Webhook verify tokens must be changed in production
        if is_prod:
            if self.whatsapp_verify_token.startswith("change-me"):
                raise ValueError("WHATSAPP_VERIFY_TOKEN must be changed for production")
            if self.instagram_verify_token.startswith("change-me"):
                raise ValueError("INSTAGRAM_VERIFY_TOKEN must be changed for production")
            if not self.meta_app_secret:
                raise ValueError("META_APP_SECRET must be set in production for webhook signature verification")

        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
