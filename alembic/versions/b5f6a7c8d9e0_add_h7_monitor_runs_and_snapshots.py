"""add_h7_monitor_runs_and_snapshots

Revision ID: b5f6a7c8d9e0
Revises: 27762f5acbcb, a2b3c4d5e6f8
Create Date: 2026-03-06 02:20:00.000000

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "b5f6a7c8d9e0"
down_revision = ("27762f5acbcb", "a2b3c4d5e6f8")
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "h7_sync_runs",
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("trigger", sa.String(length=20), nullable=False, server_default="manual"),
        sa.Column("publish_mode", sa.String(length=40), nullable=False, server_default="auto_and_json"),
        sa.Column("scope", sa.String(length=20), nullable=False, server_default="full"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="running"),
        sa.Column("deactivate_missing", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("scanned", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deactivated_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unchanged_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("categories_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("products_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("promo_detected_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("warnings", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("payload_hash", sa.String(length=128), nullable=True),
        sa.Column("snapshot_version", sa.Integer(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_h7_sync_runs")),
    )
    op.create_index("ix_h7_sync_runs_company_started", "h7_sync_runs", ["company_id", "started_at"], unique=False)
    op.create_index("ix_h7_sync_runs_company_status", "h7_sync_runs", ["company_id", "status"], unique=False)

    op.create_table(
        "h7_blueprint_snapshots",
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source_run_id", sa.Uuid(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("payload_hash", sa.String(length=128), nullable=False),
        sa.Column("json_final", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["source_run_id"], ["h7_sync_runs.id"], name=op.f("fk_h7_blueprint_snapshots_source_run_id_h7_sync_runs")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_h7_blueprint_snapshots")),
        sa.UniqueConstraint("company_id", "version", name="uq_h7_snapshots_company_version"),
    )
    op.create_index(
        "ix_h7_snapshots_company_generated",
        "h7_blueprint_snapshots",
        ["company_id", "generated_at"],
        unique=False,
    )

    op.create_table(
        "h7_sync_locks",
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("owner_token", sa.String(length=120), nullable=False),
        sa.Column("lock_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("company_id", name=op.f("pk_h7_sync_locks")),
    )


def downgrade() -> None:
    op.drop_table("h7_sync_locks")
    op.drop_index("ix_h7_snapshots_company_generated", table_name="h7_blueprint_snapshots")
    op.drop_table("h7_blueprint_snapshots")
    op.drop_index("ix_h7_sync_runs_company_status", table_name="h7_sync_runs")
    op.drop_index("ix_h7_sync_runs_company_started", table_name="h7_sync_runs")
    op.drop_table("h7_sync_runs")
