"""Schemas de GET /api/v1/products (.docs/backend/api.md §10)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from isfitness.presentation.schemas.analysis import (
    AnalysisWarningSchema,
    NutritionSchema,
)
from isfitness.presentation.schemas.common import ISODateTime


class ProductSummarySchema(BaseModel):
    """Item del listado/búsqueda."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    brand: str | None = None
    score: int | None = None
    classification: str | None = None


class ProductsListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    products: list[ProductSummarySchema]
    next_cursor: str | None = None


class ProductSchema(BaseModel):
    """Producto completo de GET /api/v1/products/{id}."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    brand: str | None = None
    fingerprint: str  # "sha256:<hex>"
    score: int | None = None
    classification: str | None = None
    nutrition: NutritionSchema | None = None
    warnings: list[AnalysisWarningSchema]
    analysis_count: int
    created_at: ISODateTime


class ProductResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product: ProductSchema
