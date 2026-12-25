"""Migración 0002 (Etapa 3): tabla ingredients + análisis en products.

- ingredients según .docs/backend/scoring.md §5 (CHECK de category y harm_score).
- products: columnas del análisis (score, classification, nutrition/
  ingredients/warnings JSONB, analysis_count) + índices name/brand.
- Seed determinista de las 20 filas de .docs/backend/scoring.md §5.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Seed mínimo (20 filas) — .docs/backend/scoring.md §5, verbatim.
_INGREDIENTS: list[dict] = [
    {
        "id": "ing_01",
        "name": "grasa trans",
        "aliases": ["grasas trans", "grasa vegetal parcialmente hidrogenada"],
        "category": "riesgoso",
        "harm_score": 95,
        "description": "OMS: las grasas trans industriales deben eliminarse; riesgo cardiovascular",
        "source": "OMS",
    },
    {
        "id": "ing_02",
        "name": "aceite parcialmente hidrogenado",
        "aliases": ["aceite hidrogenado", "shortening"],
        "category": "riesgoso",
        "harm_score": 90,
        "description": "Fuente de grasas trans industriales (OMS)",
        "source": "OMS",
    },
    {
        "id": "ing_03",
        "name": "jarabe de maiz alta fructosa",
        "aliases": [
            "hfcs",
            "jarabe de maíz de alta fructosa",
            "isoglucosa",
            "fructosa",
        ],
        "category": "riesgoso",
        "harm_score": 85,
        "description": "Azúcar añadido ultraprocesado; ligado a resistencia a la insulina en meta-análisis",
        "source": "OMS",
    },
    {
        "id": "ing_04",
        "name": "nitrito de sodio",
        "aliases": ["e250", "nitrito sódico"],
        "category": "riesgoso",
        "harm_score": 70,
        "description": "Precursor de nitrosaminas; IARC clasifica la carne procesada grupo 1",
        "source": "IARC",
    },
    {
        "id": "ing_05",
        "name": "bha",
        "aliases": ["e320", "butilhidroxianisol"],
        "category": "riesgoso",
        "harm_score": 65,
        "description": "Antioxidante sintético; IARC 2B",
        "source": "IARC",
    },
    {
        "id": "ing_06",
        "name": "dioxido de titanio",
        "aliases": ["e171", "titanium dioxide"],
        "category": "riesgoso",
        "harm_score": 60,
        "description": "EFSA 2021: no se puede considerar seguro como aditivo alimentario",
        "source": "EFSA",
    },
    {
        "id": "ing_07",
        "name": "jarabe de maiz",
        "aliases": ["corn syrup", "sirope de maiz"],
        "category": "aditivo",
        "harm_score": 60,
        "description": "Azúcar añadido ultraprocesado",
        "source": "OMS",
    },
    {
        "id": "ing_08",
        "name": "aceite de palma",
        "aliases": ["palm oil", "oleo de palma"],
        "category": "riesgoso",
        "harm_score": 55,
        "description": "Alto aporte de grasas saturadas (doble vía con §2, se documenta)",
        "source": "OMS",
    },
    {
        "id": "ing_09",
        "name": "aspartamo",
        "aliases": ["e951", "nutrasweet"],
        "category": "aditivo",
        "harm_score": 55,
        "description": "IARC 2023: \"posiblemente carcinógeno\" (2B); JECFA mantiene ADI",
        "source": "IARC",
    },
    {
        "id": "ing_10",
        "name": "nitrato de sodio",
        "aliases": ["e251"],
        "category": "aditivo",
        "harm_score": 55,
        "description": "Conservante; puede convertirse en nitrito",
        "source": "EFSA",
    },
    {
        "id": "ing_11",
        "name": "bht",
        "aliases": ["e321", "butilhidroxitolueno"],
        "category": "aditivo",
        "harm_score": 55,
        "description": "Antioxidante sintético; EFSA revaluó ADI a la baja",
        "source": "EFSA",
    },
    {
        "id": "ing_12",
        "name": "tartrazina",
        "aliases": ["e102", "yellow 5", "amarillo 5"],
        "category": "aditivo",
        "harm_score": 50,
        "description": "Colorante azoico; EFSA 2023 bajó ADI por hiperactividad infantil",
        "source": "EFSA",
    },
    {
        "id": "ing_13",
        "name": "benzoato de sodio",
        "aliases": ["e211"],
        "category": "aditivo",
        "harm_score": 50,
        "description": "Puede formar benceno en presencia de ácido ascórbico",
        "source": "EFSA",
    },
    {
        "id": "ing_14",
        "name": "rojo allura",
        "aliases": ["e129", "red 40", "colorante rojo 40"],
        "category": "aditivo",
        "harm_score": 45,
        "description": "Colorante azoico, mismo grupo de preocupación que tartrazina",
        "source": "EFSA",
    },
    {
        "id": "ing_15",
        "name": "maltodextrina",
        "aliases": ["maltilosa"],
        "category": "aditivo",
        "harm_score": 45,
        "description": "Índice glucémico muy alto; azúcar añadido encubierto",
        "source": "EFSA",
    },
    {
        "id": "ing_16",
        "name": "glutamato monosodico",
        "aliases": ["msg", "e621"],
        "category": "aditivo",
        "harm_score": 40,
        "description": "Potenciador de sabor; ADI dentro de rangos normales",
        "source": "JECFA",
    },
    {
        "id": "ing_17",
        "name": "carragenano",
        "aliases": ["e407", "carragenina"],
        "category": "aditivo",
        "harm_score": 35,
        "description": "Controvertido: inflamación intestinal en modelos animales",
        "source": "EFSA",
    },
    {
        "id": "ing_18",
        "name": "potasio sorbato",
        "aliases": ["e202", "sorbato de potasio"],
        "category": "aditivo",
        "harm_score": 30,
        "description": "Conservante de bajo riesgo documentado",
        "source": "EFSA",
    },
    {
        "id": "ing_19",
        "name": "sal",
        "aliases": ["sal de mesa", "cloruro de sodio"],
        "category": "nutriente",
        "harm_score": 0,
        "description": "El exceso se penaliza vía §2 (sodio), no aquí",
        "source": "OMS",
    },
    {
        "id": "ing_20",
        "name": "azucar anadida",
        "aliases": ["azúcar", "sucrosa", "sacarosa"],
        "category": "nutriente",
        "harm_score": 0,
        "description": "El exceso se penaliza vía §2 (azúcares), no aquí",
        "source": "OMS",
    },
]


def upgrade() -> None:
    op.create_table(
        "ingredients",
        sa.Column("id", sa.String(length=25), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "aliases",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("category", sa.String(length=16), nullable=False),
        sa.Column("harm_score", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("source", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "category IN ('nutriente', 'aditivo', 'riesgoso')",
            name="ck_ingredients_category",
        ),
        sa.CheckConstraint(
            "harm_score BETWEEN 0 AND 100", name="ck_ingredients_harm_score"
        ),
    )
    op.create_index("ix_ingredients_name", "ingredients", ["name"], unique=True)

    op.add_column("products", sa.Column("score", sa.Integer(), nullable=True))
    op.add_column(
        "products", sa.Column("classification", sa.String(length=16), nullable=True)
    )
    op.add_column("products", sa.Column("nutrition", postgresql.JSONB(), nullable=True))
    op.add_column(
        "products", sa.Column("ingredients", postgresql.JSONB(), nullable=True)
    )
    op.add_column("products", sa.Column("warnings", postgresql.JSONB(), nullable=True))
    op.add_column(
        "products",
        sa.Column(
            "analysis_count", sa.Integer(), nullable=False, server_default="0"
        ),
    )
    op.create_index("ix_products_name", "products", ["name"])
    op.create_index("ix_products_brand", "products", ["brand"])

    ingredients_table = sa.table(
        "ingredients",
        sa.column("id", sa.String),
        sa.column("name", sa.Text),
        sa.column("aliases", postgresql.ARRAY(sa.Text)),
        sa.column("category", sa.String),
        sa.column("harm_score", sa.Integer),
        sa.column("description", sa.Text),
        sa.column("source", sa.Text),
    )
    op.bulk_insert(ingredients_table, _INGREDIENTS)


def downgrade() -> None:
    op.drop_index("ix_products_brand", table_name="products")
    op.drop_index("ix_products_name", table_name="products")
    op.drop_column("products", "analysis_count")
    op.drop_column("products", "warnings")
    op.drop_column("products", "ingredients")
    op.drop_column("products", "nutrition")
    op.drop_column("products", "classification")
    op.drop_column("products", "score")
    op.drop_index("ix_ingredients_name", table_name="ingredients")
    op.drop_table("ingredients")
