"""Migración 0004: extensión pg_trgm e índices GIN en products.name/brand.

La búsqueda `GET /products?q=` usa ILIKE '%q%' (.docs/architecture/overview.md §6);
sin índices trigram GIN cada búsqueda hace un sequential scan. `brand` es
nullable pero GIN indexa igualmente las filas con valor.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        "CREATE INDEX ix_products_name_trgm "
        "ON products USING gin (name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_products_brand_trgm "
        "ON products USING gin (brand gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_products_brand_trgm")
    op.execute("DROP INDEX IF EXISTS ix_products_name_trgm")
