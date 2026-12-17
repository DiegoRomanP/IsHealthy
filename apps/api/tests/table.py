"""Tabla de ingredientes para tests — subconjunto del seed 0002.

Réplica exacta (name/aliases/harm_score/category) de las filas de
docs/scoring.md §5 que usan los tests; el seed completo vive en
alembic/versions/0002_analysis.py.
"""
from __future__ import annotations

from isfitness.domain.entities.ingredient import Ingredient


def make_table() -> list[Ingredient]:
    return [
        Ingredient(
            id="ing_01",
            name="grasa trans",
            aliases=("grasas trans",),
            category="riesgoso",
            harm_score=95,
            description="OMS: riesgo cardiovascular",
            source="OMS",
        ),
        Ingredient(
            id="ing_02",
            name="aceite parcialmente hidrogenado",
            aliases=("aceite hidrogenado", "shortening"),
            category="riesgoso",
            harm_score=90,
            description="Fuente de grasas trans industriales (OMS)",
            source="OMS",
        ),
        Ingredient(
            id="ing_03",
            name="jarabe de maiz alta fructosa",
            aliases=(
                "hfcs",
                "jarabe de maíz de alta fructosa",
                "isoglucosa",
                "fructosa",
            ),
            category="riesgoso",
            harm_score=85,
            description="Azúcar añadido ultraprocesado",
            source="OMS",
        ),
        Ingredient(
            id="ing_07",
            name="jarabe de maiz",
            aliases=("corn syrup", "sirope de maiz"),
            category="aditivo",
            harm_score=60,
            description="Azúcar añadido ultraprocesado",
            source="OMS",
        ),
        Ingredient(
            id="ing_12",
            name="tartrazina",
            aliases=("e102", "yellow 5", "amarillo 5"),
            category="aditivo",
            harm_score=50,
            description="Colorante azoico; EFSA bajó ADI",
            source="EFSA",
        ),
        Ingredient(
            id="ing_14",
            name="rojo allura",
            aliases=("e129", "red 40", "colorante rojo 40"),
            category="aditivo",
            harm_score=45,
            description="Colorante azoico",
            source="EFSA",
        ),
        Ingredient(
            id="ing_15",
            name="maltodextrina",
            aliases=("maltilosa",),
            category="aditivo",
            harm_score=45,
            description="Índice glucémico muy alto",
            source="EFSA",
        ),
        Ingredient(
            id="ing_18",
            name="potasio sorbato",
            aliases=("e202", "sorbato de potasio"),
            category="aditivo",
            harm_score=30,
            description="Conservante de bajo riesgo documentado",
            source="EFSA",
        ),
        Ingredient(
            id="ing_19",
            name="sal",
            aliases=("sal de mesa", "cloruro de sodio"),
            category="nutriente",
            harm_score=0,
            description="El exceso se penaliza vía sodio (§2), no aquí",
            source="OMS",
        ),
        Ingredient(
            id="ing_20",
            name="azucar anadida",
            aliases=("azúcar", "sucrosa", "sacarosa"),
            category="nutriente",
            harm_score=0,
            description="El exceso se penaliza vía azúcares (§2), no aquí",
            source="OMS",
        ),
    ]
