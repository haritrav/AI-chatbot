"""Add security_events table and temporary account restriction columns on users.

Revision ID: 0005_security_events
Revises: 0004_document_file_content
Create Date: 2026-12-31
"""

from alembic import op
import sqlalchemy as sa


revision = "0005_security_events"
down_revision = "0004_document_file_content"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("restricted_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("restriction_reason", sa.Text(), nullable=True))

    op.create_table(
        "security_events",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("session_id", sa.String(length=128), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("activity_classification", sa.String(length=20), nullable=False, server_default="suspicious"),
        sa.Column("risk_points", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("risk_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("risk_classification", sa.String(length=20), nullable=False, server_default="low"),
        sa.Column("detection_reason", sa.Text(), nullable=False),
        sa.Column("action_taken", sa.String(length=64), nullable=False, server_default="monitored"),
        sa.Column("review_status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("investigation_notes", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dedup_key", sa.String(length=128), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_security_events_user_id", "security_events", ["user_id"])
    op.create_index("ix_security_events_session_id", "security_events", ["session_id"])
    op.create_index("ix_security_events_event_type", "security_events", ["event_type"])
    op.create_index("ix_security_events_activity_classification", "security_events", ["activity_classification"])
    op.create_index("ix_security_events_risk_classification", "security_events", ["risk_classification"])
    op.create_index("ix_security_events_review_status", "security_events", ["review_status"])
    op.create_index("ix_security_events_dedup_key", "security_events", ["dedup_key"])
    op.create_index("ix_security_events_created_at", "security_events", ["created_at"])
    op.create_index("ix_security_events_expires_at", "security_events", ["expires_at"])
    op.create_index("ix_security_events_user_created", "security_events", ["user_id", "created_at"])
    op.create_index("ix_security_events_review_risk", "security_events", ["review_status", "risk_classification"])


def downgrade() -> None:
    op.drop_index("ix_security_events_review_risk", table_name="security_events")
    op.drop_index("ix_security_events_user_created", table_name="security_events")
    op.drop_index("ix_security_events_expires_at", table_name="security_events")
    op.drop_index("ix_security_events_created_at", table_name="security_events")
    op.drop_index("ix_security_events_dedup_key", table_name="security_events")
    op.drop_index("ix_security_events_review_status", table_name="security_events")
    op.drop_index("ix_security_events_risk_classification", table_name="security_events")
    op.drop_index("ix_security_events_activity_classification", table_name="security_events")
    op.drop_index("ix_security_events_event_type", table_name="security_events")
    op.drop_index("ix_security_events_session_id", table_name="security_events")
    op.drop_index("ix_security_events_user_id", table_name="security_events")
    op.drop_table("security_events")
    op.drop_column("users", "restriction_reason")
    op.drop_column("users", "restricted_until")
