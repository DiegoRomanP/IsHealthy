"""FakeGeminiExtractor — determinista, sin red ni API key (dev/tests).

Selección por hash de la imagen: misma imagen → mismo producto, siempre.
Se usa automáticamente cuando GEMINI_API_KEY está vacía, así dev y tests
corren sin key ni red. Los fixtures replican los ejemplos §8 de
.docs/backend/scoring.md (scores esperados 28, 69 y 32).
"""
from __future__ import annotations

import hashlib
from decimal import Decimal
from typing import Any, Sequence

from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.ports.extractor import ExtractedProductData

# Fixtures: ejemplos numéricos de .docs/backend/scoring.md §8.
DEFAULT_FIXTURES: tuple[dict[str, Any], ...] = (
    {
        "name": "Barrita de cereal Crunchy",
        "brand": "NutriBar",
        "ingredients": ("jarabe de maíz de alta fructosa", "harina de trigo integral"),
        "nutrition": {
            "serving_size": "40 g",
            "calories_kcal": 180,
            "sugars_g": "8.2",
            "added_sugars_g": "6.0",
            "sodium_mg": 210,
            "saturated_fat_g": "1.2",
            "fiber_g": "2.0",
            "protein_g": "3.5",
        },
    },
    {
        "name": "Lentejas cocidas",
        "brand": "Legumbres del Sur",
        "ingredients": ("lentejas", "sal", "potasio sorbato"),
        "nutrition": {
            "serving_size": "120 g",
            "calories_kcal": 150,
            "sugars_g": "1.0",
            "added_sugars_g": None,
            "sodium_mg": 115,
            "saturated_fat_g": "0.3",
            "fiber_g": "7.0",
            "protein_g": "9.0",
        },
    },
    {
        "name": "Yogur fresa",
        "brand": "Lácteos Los Prados",
        "ingredients": ("leche descremada", "azúcar", "rojo allura"),
        "nutrition": {
            "serving_size": "125 g",
            "calories_kcal": 110,
            "sugars_g": 18,
            "added_sugars_g": None,
            "sodium_mg": 80,
            "saturated_fat_g": "2.5",
            "fiber_g": 0,
            "protein_g": 7,
        },
    },
)


def _dec(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _to_extracted(data: dict[str, Any]) -> ExtractedProductData:
    nutrition = NutritionPerServing(
        serving_size=data["nutrition"].get("serving_size"),
        calories_kcal=_dec(data["nutrition"].get("calories_kcal")),
        sugars_g=_dec(data["nutrition"].get("sugars_g")),
        added_sugars_g=_dec(data["nutrition"].get("added_sugars_g")),
        sodium_mg=_dec(data["nutrition"].get("sodium_mg")),
        saturated_fat_g=_dec(data["nutrition"].get("saturated_fat_g")),
        fiber_g=_dec(data["nutrition"].get("fiber_g")),
        protein_g=_dec(data["nutrition"].get("protein_g")),
    )
    return ExtractedProductData(
        name=data["name"],
        brand=data.get("brand"),
        ingredients=tuple(data["ingredients"]),
        nutrition=nutrition,
    )


class FakeGeminiExtractor:
    """Extractor determinista; `calls` permite assert de 'sin 2ª extracción'."""

    def __init__(self, fixtures: Sequence[dict[str, Any]] | None = None) -> None:
        self._fixtures: tuple[dict[str, Any], ...] = (
            tuple(fixtures) if fixtures is not None else DEFAULT_FIXTURES
        )
        self.calls = 0

    async def extract(self, image: bytes, content_type: str) -> ExtractedProductData:
        self.calls += 1
        index = int.from_bytes(hashlib.sha256(image).digest()[:8], "big") % len(
            self._fixtures
        )
        return _to_extracted(self._fixtures[index])
