"""ScoreProduct — puntúa datos ya extraídos contra la tabla de ingredientes.

Caso de uso puro y reutilizable (.docs/backend/scoring.md §9): el motor es
determinista, así que este caso de uso no tiene estado ni reloj. La IA
jamás puntúa; solo extrae.
"""
from __future__ import annotations

from isfitness.domain.entities.health_score import HealthScore
from isfitness.domain.ports.extractor import ExtractedProductData
from isfitness.domain.ports.repositories import IngredientRepository
from isfitness.domain.scoring.engine import score as score_product


class ScoreProduct:
    def __init__(self, ingredients: IngredientRepository) -> None:
        self._ingredients = ingredients

    async def execute(self, extracted: ExtractedProductData) -> HealthScore:
        table = await self._ingredients.list_all()
        return score_product(extracted, table)
