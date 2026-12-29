"""Persist uploaded file bytes in documents.file_content for durable serverless retention.

Revision ID: 0004_document_file_content
Revises: 0003_allow_csv_json_types
Create Date: 2026-12-29
"""

from alembic import op
import sqlalchemy as sa


revision = "0004_document_file_content"
down_revision = "0003_allow_csv_json_types"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("file_content", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_column("documents", "file_content")
