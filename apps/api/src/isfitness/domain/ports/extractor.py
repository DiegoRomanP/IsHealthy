"""Puerto ProductExtractor + DTO de extracción (Gemini Vision en infra).

El extractor SOLO extrae datos del envase (nombre, marca, ingredientes,
tabla nutricional por porción); el scoring es local y determinista.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from isfitness.domain.entities.nutrition import NutritionPerServing


@dataclass(frozen=True, slots=True)
class ExtractedProductData:
    name: str
    brand: str | None
    ingredients: tuple[str, ...]
    nutrition: NutritionPerServing
    front_claims: tuple[str, ...] = ()
    barcode: str | None = None
    category: str | None = None
    ocr_confidence: float | None = None
    recognition_source: str = "ocr_fast"


class ProductExtractor(Protocol):
    async def extract(self, image: bytes, content_type: str) -> ExtractedProductData:
        """Extrae los datos del envase; ExtractionFailedError si no es legible."""
        ...
