"""NutritionPerServing — tabla nutricional por porción (.docs/backend/api.md §9).

Valores Decimal | None: None = no declarado en el envase (0 puntos y
descalifica el bonus de coherencia en el motor, .docs/backend/scoring.md §2).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class NutritionPerServing:
    serving_size: str | None = None
    calories_kcal: Decimal | None = None
    sugars_g: Decimal | None = None
    added_sugars_g: Decimal | None = None
    sodium_mg: Decimal | None = None
    saturated_fat_g: Decimal | None = None
    fiber_g: Decimal | None = None
    protein_g: Decimal | None = None
