from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from isfitness.presentation.schemas.analysis import NutritionSchema

IngredientKindLiteral = Literal[
    "alimento",
    "nutriente",
    "ingrediente_culinario",
    "aditivo",
    "colorante",
    "conservante",
    "edulcorante",
    "emulsionante",
    "riesgoso",
]

NutritiousVerdictLiteral = Literal["nutritivo", "moderado", "poco_nutritivo"]


class AllergenAlertSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allergen: str
    label: str
    triggered_by: list[str]
    precautions: list[str]


class IngredientExplanationSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_name: str
    canonical_name: str | None = None
    kind: IngredientKindLiteral
    is_nutritious: bool | None = None
    nutritional_value: str
    why_explanation: str
    allergens: list[str]
    allergy_precautions: list[str]
    health_effects: str
    source: str
    known: bool


class ProductExplanationSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str | None = None
    product_name: str
    is_nutritious_verdict: NutritiousVerdictLiteral
    summary: str
    positive_factors: list[str]
    negative_factors: list[str]
    allergen_alerts: list[AllergenAlertSchema]
    ingredient_explanations: list[IngredientExplanationSchema]


class ExplainIngredientsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_name: str = Field(min_length=1, max_length=200)
    ingredients: list[str] = Field(min_length=1, max_length=200)
    nutrition: NutritionSchema | None = None
