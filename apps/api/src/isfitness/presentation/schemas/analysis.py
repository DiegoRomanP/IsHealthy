"""Schemas de POST /api/v1/analysis (.docs/backend/api.md §9)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class NutritionSchema(BaseModel):
    """Tabla nutricional por porción; null cuando no está declarada."""

    model_config = ConfigDict(extra="forbid")

    serving_size: str | None = None
    calories_kcal: float | None = None
    sugars_g: float | None = None
    added_sugars_g: float | None = None
    sodium_mg: float | None = None
    saturated_fat_g: float | None = None
    fiber_g: float | None = None
    protein_g: float | None = None


class AnalysisIngredientSchema(BaseModel):
    """Ingrediente del envase + su fila matched en la tabla (§9)."""

    model_config = ConfigDict(extra="forbid")

    name: str
    matched: bool
    harm_score: int | None = None
    category: str | None = None
    description: str | None = None


class AnalysisWarningSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str  # ingredient | nutrient
    code: str
    message: str


class AnalysisProductRefSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    brand: str | None = None


class AnalysisSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fingerprint: str  # "sha256:<hex>"
    product: AnalysisProductRefSchema
    ingredients: list[AnalysisIngredientSchema]
    nutrition: NutritionSchema
    score: int
    classification: str
    warnings: list[AnalysisWarningSchema]


class AnalysisResponse(BaseModel):
    """202 análisis nuevo · 200 cache hit (.docs/backend/api.md §9)."""

    model_config = ConfigDict(extra="forbid")

    analysis: AnalysisSchema
    cached: bool
