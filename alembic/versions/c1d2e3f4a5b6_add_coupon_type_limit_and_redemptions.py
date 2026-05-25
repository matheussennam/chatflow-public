"""add_coupon_type_limit_and_redemptions

Revision ID: c1d2e3f4a5b6
Revises: b5f6a7c8d9e0
Create Date: 2026-03-06 14:35:00.000000

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "c1d2e3f4a5b6"
down_revision = "b5f6a7c8d9e0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "coupons",
        sa.Column("coupon_type", sa.String(length=50), nullable=False, server_default="geral"),
    )
    op.add_column(
        "coupons",
        sa.Column("max_uses_per_contact", sa.Integer(), nullable=True),
    )
    op.alter_column("coupons", "coupon_type", server_default=None)

    op.create_table(
        "coupon_redemptions",
        sa.Column("company_id", sa.String(length=64), nullable=False),
        sa.Column("coupon_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.String(length=128), nullable=False),
        sa.Column("contact_name", sa.String(length=200), nullable=True),
        sa.Column(
            "channel",
            sa.Enum("WHATSAPP", "INSTAGRAM", name="channel", native_enum=False),
            nullable=False,
        ),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("source_flow", sa.String(length=200), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["coupon_id"], ["coupons.id"], name=op.f("fk_coupon_redemptions_coupon_id_coupons")),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_coupon_redemptions_conversation_id_conversations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_coupon_redemptions")),
    )
    op.create_index(
        "ix_coupon_redemption_company_coupon",
        "coupon_redemptions",
        ["company_id", "coupon_id"],
        unique=False,
    )
    op.create_index(
        "ix_coupon_redemption_company_contact",
        "coupon_redemptions",
        ["company_id", "contact_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_coupon_redemption_company_contact", table_name="coupon_redemptions")
    op.drop_index("ix_coupon_redemption_company_coupon", table_name="coupon_redemptions")
    op.drop_table("coupon_redemptions")
    op.drop_column("coupons", "max_uses_per_contact")
    op.drop_column("coupons", "coupon_type")
