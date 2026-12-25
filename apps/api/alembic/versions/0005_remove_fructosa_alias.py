"""Migración 0005 (datos): elimina el alias engañoso `fructosa` de HFCS.

La fructosa es un monosacárido, no jarabe de maíz de alta fructosa; matchear
`fructosa` contra HFCS marcaba productos con fructosa como riesgosos (85).
.docs/backend/scoring.md §5 ya no incluye ese alias.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE ingredients "
        "SET aliases = array_remove(aliases, 'fructosa'), updated_at = now() "
        "WHERE id = 'ing_03' AND 'fructosa' = ANY(aliases)"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE ingredients "
        "SET aliases = array_append(aliases, 'fructosa'), updated_at = now() "
        "WHERE id = 'ing_03' AND NOT ('fructosa' = ANY(aliases))"
    )
