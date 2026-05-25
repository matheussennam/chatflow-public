"""add_automation_flows_catalog_leads_appointments_coupons

Revision ID: a2b3c4d5e6f7
Revises: 676a36a59887
Create Date: 2025-06-01 00:00:00.000000

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'a2b3c4d5e6f7'
down_revision = '676a36a59887'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Alter conversations: add contact_name and contact_profile ──
    op.add_column('conversations', sa.Column('contact_name', sa.String(length=200), nullable=True))
    op.add_column('conversations', sa.Column('contact_profile', sa.JSON(), nullable=False, server_default='{}'))

    # ── Automation Flows ──
    op.create_table('automation_flows',
        sa.Column('company_id', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('trigger_keywords', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('channel', sa.String(length=20), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='draft'),
        sa.Column('priority', sa.Integer(), nullable=False, server_default='100'),
        sa.Column('steps', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('stats', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_automation_flows'))
    )
    op.create_index('ix_flow_company_status', 'automation_flows', ['company_id', 'status'], unique=False)

    # ── Catalog Items ──
    op.create_table('catalog_items',
        sa.Column('company_id', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('price', sa.String(length=50), nullable=False),
        sa.Column('image_url', sa.String(length=500), nullable=True),
        sa.Column('category', sa.String(length=100), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('metadata_json', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_catalog_items'))
    )
    op.create_index('ix_catalog_company_category', 'catalog_items', ['company_id', 'category'], unique=False)

    # ── Leads ──
    op.create_table('leads',
        sa.Column('company_id', sa.String(length=64), nullable=False),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('contact_id', sa.String(length=128), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=True),
        sa.Column('email', sa.String(length=200), nullable=True),
        sa.Column('phone', sa.String(length=50), nullable=True),
        sa.Column('interest', sa.String(length=255), nullable=True),
        sa.Column('source_flow', sa.String(length=200), nullable=True),
        sa.Column('tags', sa.JSON(), nullable=False, server_default='[]'),
        sa.Column('extra_data', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('conversation_id', sa.Uuid(), sa.ForeignKey('conversations.id'), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_leads'))
    )
    op.create_index('ix_lead_company_channel', 'leads', ['company_id', 'channel'], unique=False)
    op.create_index('ix_lead_company_contact', 'leads', ['company_id', 'contact_id'], unique=False)

    # ── Appointments ──
    op.create_table('appointments',
        sa.Column('company_id', sa.String(length=64), nullable=False),
        sa.Column('contact_id', sa.String(length=128), nullable=False),
        sa.Column('contact_name', sa.String(length=200), nullable=True),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('scheduled_date', sa.String(length=10), nullable=False),
        sa.Column('scheduled_time', sa.String(length=5), nullable=False),
        sa.Column('service', sa.String(length=200), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='pending'),
        sa.Column('conversation_id', sa.Uuid(), sa.ForeignKey('conversations.id'), nullable=True),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_appointments'))
    )
    op.create_index('ix_appointment_company_date', 'appointments', ['company_id', 'scheduled_date'], unique=False)
    op.create_index('ix_appointment_company_status', 'appointments', ['company_id', 'status'], unique=False)

    # ── Coupons ──
    op.create_table('coupons',
        sa.Column('company_id', sa.String(length=64), nullable=False),
        sa.Column('code', sa.String(length=50), nullable=False),
        sa.Column('description', sa.String(length=255), nullable=True),
        sa.Column('discount_percent', sa.Integer(), nullable=True),
        sa.Column('discount_value', sa.String(length=50), nullable=True),
        sa.Column('max_uses', sa.Integer(), nullable=True),
        sa.Column('current_uses', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('valid_until', sa.String(length=10), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_coupons')),
        sa.UniqueConstraint('company_id', 'code', name='uq_coupons_company_code')
    )
    op.create_index('ix_coupon_company_active', 'coupons', ['company_id', 'is_active'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_coupon_company_active', table_name='coupons')
    op.drop_table('coupons')
    op.drop_index('ix_appointment_company_status', table_name='appointments')
    op.drop_index('ix_appointment_company_date', table_name='appointments')
    op.drop_table('appointments')
    op.drop_index('ix_lead_company_contact', table_name='leads')
    op.drop_index('ix_lead_company_channel', table_name='leads')
    op.drop_table('leads')
    op.drop_index('ix_catalog_company_category', table_name='catalog_items')
    op.drop_table('catalog_items')
    op.drop_index('ix_flow_company_status', table_name='automation_flows')
    op.drop_table('automation_flows')
    op.drop_column('conversations', 'contact_profile')
    op.drop_column('conversations', 'contact_name')
