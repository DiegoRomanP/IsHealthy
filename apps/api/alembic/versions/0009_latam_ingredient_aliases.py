from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ALIAS_ADDITIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ing_03", ("jarabe de alta fructosa",)),
    ("ing_12", ("tartracina", "tartrazine")),
    ("ing_17", ("sin 407", "ins 407")),
    ("ing_29", ("caramelo clase iv", "carameloclase iv", "caramelo iv")),
    ("ing_75", ("lecitina de soya", "sin 322", "ins 322")),
    ("ing_105", ("harina de trigo fortificada",)),
    ("ing_116", ("fosfato disodico", "sin 339", "ins 339")),
)


def upgrade() -> None:
    conn = op.get_bind()
    stmt = sa.text(
        "UPDATE ingredients "
        "SET aliases = array_append(aliases, CAST(:alias AS text)), updated_at = now() "
        "WHERE id = :id AND NOT (CAST(:alias AS text) = ANY(aliases))"
    )
    for ing_id, aliases in _ALIAS_ADDITIONS:
        for alias in aliases:
            conn.execute(stmt, {"id": ing_id, "alias": alias})


def downgrade() -> None:
    conn = op.get_bind()
    stmt = sa.text(
        "UPDATE ingredients "
        "SET aliases = array_remove(aliases, CAST(:alias AS text)), updated_at = now() "
        "WHERE id = :id AND CAST(:alias AS text) = ANY(aliases)"
    )
    for ing_id, aliases in _ALIAS_ADDITIONS:
        for alias in aliases:
            conn.execute(stmt, {"id": ing_id, "alias": alias})
