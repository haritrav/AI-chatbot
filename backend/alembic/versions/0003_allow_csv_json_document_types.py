"""Allow CSV and JSON document file types in documents_file_type_check constraint.

Revision ID: 0003_allow_csv_json_types
Revises: 0002_document_chunks
Create Date: 2026-12-29
"""

from alembic import op


revision = "0003_allow_csv_json_types"
down_revision = "0002_document_chunks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.documents DROP CONSTRAINT IF EXISTS documents_file_type_check")
        op.execute(
            "ALTER TABLE public.documents ADD CONSTRAINT documents_file_type_check "
            "CHECK (file_type IN ('pdf', 'txt', 'docx', 'csv', 'json'))"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TABLE public.documents DROP CONSTRAINT IF EXISTS documents_file_type_check")
        op.execute(
            "ALTER TABLE public.documents ADD CONSTRAINT documents_file_type_check "
            "CHECK (file_type IN ('pdf', 'txt', 'docx'))"
        )
