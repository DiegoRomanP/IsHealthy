from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class VisualCandidate:
    product_id: str
    name: str
    brand: str | None
    score: int | None
    classification: str | None
    similarity: float
    image_id: str | None


@dataclass(frozen=True, slots=True)
class AnalysisJob:
    id: str
    user_id: str
    status: str
    image_id: str
    barcode: str | None
    result_product_id: str | None
    candidate_products: tuple[VisualCandidate, ...]
    ocr_provider: str | None
    latency_ms: int | None
    error_code: str | None
    created_at: datetime
    updated_at: datetime
