from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Channel(enum.StrEnum):
    WHATSAPP = "whatsapp"
    INSTAGRAM = "instagram"


class ConversationStatus(enum.StrEnum):
    OPEN = "open"
    HANDOFF = "handoff"
    CLOSED = "closed"


class MessageDirection(enum.StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"
    SYSTEM = "system"


class TemplateMatchMode(enum.StrEnum):
    CONTAINS = "contains"
    EXACT = "exact"
    STARTS_WITH = "starts_with"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class UUIDMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class Conversation(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "conversations"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    channel: Mapped[Channel] = mapped_column(Enum(Channel, native_enum=False), nullable=False)
    external_contact_id: Mapped[str] = mapped_column(String(128), nullable=False)
    external_thread_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    contact_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    contact_profile: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[ConversationStatus] = mapped_column(
        Enum(ConversationStatus, native_enum=False),
        nullable=False,
        default=ConversationStatus.OPEN,
    )
    handoff_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    messages: Mapped[list[Message]] = relationship(back_populates="conversation")
    sessions: Mapped[list[Session]] = relationship(back_populates="conversation")

    __table_args__ = (Index("ix_conversation_company_channel_contact", "company_id", "channel", "external_contact_id"),)


class Message(Base, UUIDMixin):
    __tablename__ = "messages"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id"), nullable=False)
    channel: Mapped[Channel] = mapped_column(Enum(Channel, native_enum=False), nullable=False)
    direction: Mapped[MessageDirection] = mapped_column(Enum(MessageDirection, native_enum=False), nullable=False)
    contact_id: Mapped[str] = mapped_column(String(128), nullable=False)
    external_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    template_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="received")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")

    __table_args__ = (
        Index("ix_message_company_conversation", "company_id", "conversation_id"),
        Index("ix_message_external_message_id", "external_message_id"),
    )


class Session(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "sessions"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id"), nullable=False)
    channel: Mapped[Channel] = mapped_column(Enum(Channel, native_enum=False), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    state: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    conversation: Mapped[Conversation] = relationship(back_populates="sessions")

    __table_args__ = (Index("ix_session_company_conversation_active", "company_id", "conversation_id", "is_active"),)


class Template(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "templates"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    key: Mapped[str] = mapped_column(String(100), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    channel: Mapped[Channel | None] = mapped_column(Enum(Channel, native_enum=False), nullable=True)
    match_mode: Mapped[TemplateMatchMode] = mapped_column(Enum(TemplateMatchMode, native_enum=False), nullable=False)
    match_value: Mapped[str] = mapped_column(String(255), nullable=False)
    response_text: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        UniqueConstraint("company_id", "key", name="uq_templates_company_key"),
        Index("ix_template_company_channel_active", "company_id", "channel", "is_active"),
    )


class Setting(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "settings"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    key: Mapped[str] = mapped_column(String(100), nullable=False)
    value: Mapped[dict[str, Any] | list[Any] | str | int | float | bool | None] = mapped_column(
        JSON,
        nullable=True,
    )

    __table_args__ = (
        UniqueConstraint("company_id", "key", name="uq_settings_company_key"),
        Index("ix_settings_company_key", "company_id", "key"),
    )


# ── Automation Flow Models ──


class FlowStatus(enum.StrEnum):
    ACTIVE = "active"
    DRAFT = "draft"
    PAUSED = "paused"


class FlowStepType(enum.StrEnum):
    SEND_MESSAGE = "send_message"
    SEND_BUTTONS = "send_buttons"
    SEND_LIST = "send_list"
    ASK_QUESTION = "ask_question"
    SEND_CATALOG = "send_catalog"
    CAPTURE_LEAD = "capture_lead"
    SEND_COUPON = "send_coupon"
    SCHEDULE = "schedule"
    CONDITION = "condition"
    DELAY = "delay"
    HANDOFF = "handoff"
    HTTP_REQUEST = "http_request"


class AutomationFlow(Base, UUIDMixin, TimestampMixin):
    """Fluxo de automação completo com múltiplos passos."""

    __tablename__ = "automation_flows"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    trigger_keywords: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    channel: Mapped[Channel | None] = mapped_column(Enum(Channel, native_enum=False), nullable=True)
    status: Mapped[FlowStatus] = mapped_column(
        Enum(FlowStatus, native_enum=False), nullable=False, default=FlowStatus.DRAFT
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    stats: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    __table_args__ = (Index("ix_flow_company_status", "company_id", "status"),)


class CatalogItem(Base, UUIDMixin, TimestampMixin):
    """Produto no catálogo para envio automático."""

    __tablename__ = "catalog_items"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price: Mapped[str] = mapped_column(String(50), nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    __table_args__ = (Index("ix_catalog_company_category", "company_id", "category"),)


class H7SyncRun(Base, UUIDMixin):
    """Histórico de execuções do monitor de catálogo H7."""

    __tablename__ = "h7_sync_runs"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    trigger: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")
    publish_mode: Mapped[str] = mapped_column(String(40), nullable=False, default="auto_and_json")
    scope: Mapped[str] = mapped_column(String(20), nullable=False, default="full")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")
    deactivate_missing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    scanned: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deactivated_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unchanged_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    categories_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    products_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    promo_detected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    snapshot_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    __table_args__ = (
        Index("ix_h7_sync_runs_company_started", "company_id", "started_at"),
        Index("ix_h7_sync_runs_company_status", "company_id", "status"),
    )


class H7BlueprintSnapshot(Base, UUIDMixin):
    """Snapshot versionado do JSON_FINAL completo do bot."""

    __tablename__ = "h7_blueprint_snapshots"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    source_run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("h7_sync_runs.id"), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    json_final: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    __table_args__ = (
        UniqueConstraint("company_id", "version", name="uq_h7_snapshots_company_version"),
        Index("ix_h7_snapshots_company_generated", "company_id", "generated_at"),
    )


class H7SyncLock(Base):
    """Lock de concorrência para impedir execução simultânea por empresa."""

    __tablename__ = "h7_sync_locks"

    company_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_token: Mapped[str] = mapped_column(String(120), nullable=False)
    lock_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Lead(Base, UUIDMixin, TimestampMixin):
    """Lead capturado via automação."""

    __tablename__ = "leads"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    channel: Mapped[Channel] = mapped_column(Enum(Channel, native_enum=False), nullable=False)
    contact_id: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    interest: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_flow: Mapped[str | None] = mapped_column(String(200), nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    extra_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("conversations.id"), nullable=True)

    __table_args__ = (
        Index("ix_lead_company_channel", "company_id", "channel"),
        Index("ix_lead_company_contact", "company_id", "contact_id"),
    )


class AppointmentStatus(enum.StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class Appointment(Base, UUIDMixin, TimestampMixin):
    """Agendamento feito via automação."""

    __tablename__ = "appointments"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    contact_id: Mapped[str] = mapped_column(String(128), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    channel: Mapped[Channel] = mapped_column(Enum(Channel, native_enum=False), nullable=False)
    scheduled_date: Mapped[str] = mapped_column(String(10), nullable=False)
    scheduled_time: Mapped[str] = mapped_column(String(5), nullable=False)
    service: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(AppointmentStatus, native_enum=False), nullable=False, default=AppointmentStatus.PENDING
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("conversations.id"), nullable=True)

    __table_args__ = (
        Index("ix_appointment_company_date", "company_id", "scheduled_date"),
        Index("ix_appointment_company_status", "company_id", "status"),
    )


class Coupon(Base, UUIDMixin, TimestampMixin):
    """Cupom de desconto para envio via automação."""

    __tablename__ = "coupons"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    discount_percent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discount_value: Mapped[str | None] = mapped_column(String(50), nullable=True)
    coupon_type: Mapped[str] = mapped_column(String(50), nullable=False, default="geral")
    max_uses: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_uses_per_contact: Mapped[int | None] = mapped_column(Integer, nullable=True)
    current_uses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_until: Mapped[str | None] = mapped_column(String(10), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_coupons_company_code"),
        Index("ix_coupon_company_active", "company_id", "is_active"),
    )


class CouponRedemption(Base, UUIDMixin, TimestampMixin):
    """Registra cada utilização/envio de cupom por contato via fluxo."""

    __tablename__ = "coupon_redemptions"

    company_id: Mapped[str] = mapped_column(String(64), nullable=False)
    coupon_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("coupons.id"), nullable=False)
    contact_id: Mapped[str] = mapped_column(String(128), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    channel: Mapped[Channel] = mapped_column(Enum(Channel, native_enum=False), nullable=False)
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("conversations.id"), nullable=True)
    source_flow: Mapped[str | None] = mapped_column(String(200), nullable=True)

    __table_args__ = (
        Index("ix_coupon_redemption_company_coupon", "company_id", "coupon_id"),
        Index("ix_coupon_redemption_company_contact", "company_id", "contact_id"),
    )


# ── User & Auth Models ──


class PlanTier(enum.StrEnum):
    STARTER = "starter"
    PRO = "pro"
    BUSINESS = "business"


class User(Base, UUIDMixin, TimestampMixin):
    """Usuário/tenant do SaaS."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    company_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    plan: Mapped[PlanTier] = mapped_column(Enum(PlanTier, native_enum=False), nullable=False, default=PlanTier.STARTER)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stripe_customer_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(100), nullable=True)

    __table_args__ = (
        Index("ix_user_email", "email"),
        Index("ix_user_company_id", "company_id"),
    )
