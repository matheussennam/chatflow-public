"""Add message idempotency constraint

Revision ID: a2b3c4d5e6f8
Revises: a2b3c4d5e6f7
Create Date: 2026-03-05 00:00:00.000000

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision = 'a2b3c4d5e6f8'
down_revision = 'a2b3c4d5e6f7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add UNIQUE constraint to prevent duplicate inbound messages."""
    op.create_index(
        'uq_message_idempotency',
        'messages',
        ['company_id', 'channel', 'external_message_id'],
        unique=True,
        postgresql_where=text("direction = 'inbound' AND external_message_id IS NOT NULL"),
    )


def downgrade() -> None:
    """Remove idempotency constraint."""
    op.drop_index('uq_message_idempotency', table_name='messages')
