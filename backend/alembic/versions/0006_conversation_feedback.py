"""Add conversation rating and feedback columns.

Revision ID: 0006_conversation_feedback
Revises: 0005_security_events
Create Date: 2026-12-31
"""

from alembic import op
import sqlalchemy as sa


revision = "0006_conversation_feedback"
down_revision = "0005_security_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("rating", sa.Integer(), nullable=True))
    op.add_column("conversations", sa.Column("feedback_comment", sa.Text(), nullable=True))
    op.add_column(
        "conversations",
        sa.Column("feedback_submitted_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("conversations", "feedback_submitted_at")
    op.drop_column("conversations", "feedback_comment")
    op.drop_column("conversations", "rating")
