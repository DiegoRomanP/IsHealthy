"""Migración 0003 (revisión integral): índice de productos recientes.

GET /products sin `q` lista los recientes en keyset (created_at DESC,
id DESC); sin este índice cada página es un sort completo de la tabla.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_products_created_at_id",
        "products",
        [sa.text("created_at DESC"), sa.text("id DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_products_created_at_id", table_name="products")
