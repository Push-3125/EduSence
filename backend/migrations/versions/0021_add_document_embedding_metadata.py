"""Add embedding_model and embedding_dimension metadata columns to documents table.

Architecture Design v1.5 (§5, p.53):
"The model name and dimension are recorded when documents are indexed."

Revision ID: 0021_add_doc_embedding_meta
Revises: 0020_add_user_ai_data_consent
Create Date: 2026-12-06 19:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021_add_doc_embedding_meta"
down_revision: str | None = "0020_add_user_ai_data_consent"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column(
            "embedding_model",
            sa.String(length=120),
            nullable=True,
        ),
    )
    op.add_column(
        "documents",
        sa.Column(
            "embedding_dimension",
            sa.Integer(),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("documents", "embedding_dimension")
    op.drop_column("documents", "embedding_model")
