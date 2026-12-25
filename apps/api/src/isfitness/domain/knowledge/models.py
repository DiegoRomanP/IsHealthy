from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class IngredientKnowledgeEntry:
    canonical_name: str
    aliases: tuple[str, ...]
    kind: str
    is_nutritious: bool
    nutritional_value: str
    why_explanation: str
    allergens: tuple[str, ...]
    allergy_precautions: tuple[str, ...]
    health_effects: str
    source: str


@dataclass(frozen=True, slots=True)
class AllergenAlert:
    allergen: str
    label: str
    triggered_by: tuple[str, ...]
    precautions: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class IngredientExplanation:
    raw_name: str
    canonical_name: str | None
    kind: str
    is_nutritious: bool | None
    nutritional_value: str
    why_explanation: str
    allergens: tuple[str, ...]
    allergy_precautions: tuple[str, ...]
    health_effects: str
    source: str
    known: bool


@dataclass(frozen=True, slots=True)
class ProductExplanation:
    product_id: str | None
    product_name: str
    is_nutritious_verdict: str
    summary: str
    positive_factors: tuple[str, ...]
    negative_factors: tuple[str, ...]
    allergen_alerts: tuple[AllergenAlert, ...]
    ingredient_explanations: tuple[IngredientExplanation, ...]
