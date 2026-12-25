"""Entidad Product — producto canónico deduplicado por huella (fingerprint).

La huella es sha256 del nombre+marca normalizados (.docs/backend/scoring.md):
mismo producto → misma huella → misma fila. El score se persiste al
momento del análisis, por lo que ampliar la tabla de ingredientes no
cambia el score de productos ya puntuados.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from isfitness.domain.entities.claim_alert import ClaimAlert
from isfitness.domain.entities.health_score import Warning
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.scoring.matching import IngredientMatch


@dataclass(frozen=True, slots=True)
class Product:
    id: str
    name: str
    brand: str | None
    fingerprint: str | None
    created_at: datetime
    # Campos poblados por el análisis (Etapa 3); None hasta analizar.
    score: int | None = None
    classification: str | None = None
    nutrition: NutritionPerServing | None = None
    ingredients: tuple[IngredientMatch, ...] = field(default_factory=tuple)
    warnings: tuple[Warning, ...] = field(default_factory=tuple)
    analysis_count: int = 0
    barcode: str | None = None
    category: str | None = None
    nova_group: int | None = None
    front_claims: tuple[str, ...] = field(default_factory=tuple)
    claim_alerts: tuple[ClaimAlert, ...] = field(default_factory=tuple)
    verification_status: str = "unverified"
    ocr_confidence: float | None = None
    recognition_source: str = "ocr_fast"
    image_id: str | None = None
