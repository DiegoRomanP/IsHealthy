from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends

from isfitness.application.use_cases.explain_product import ExplainProduct
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.knowledge.models import ProductExplanation
from isfitness.domain.ports.repositories import ProductRepository
from isfitness.presentation.dependencies import get_product_repo, get_token_user_id
from isfitness.presentation.schemas.analysis import NutritionSchema
from isfitness.presentation.schemas.explanations import (
    AllergenAlertSchema,
    ExplainIngredientsRequest,
    IngredientExplanationSchema,
    IngredientKindLiteral,
    NutritiousVerdictLiteral,
    ProductExplanationSchema,
)

router = APIRouter(tags=["explanations"])


def get_explain_product(
    products: ProductRepository = Depends(get_product_repo),
) -> ExplainProduct:
    return ExplainProduct(products)


def _to_decimal(value: float | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _nutrition_from_schema(schema: NutritionSchema | None) -> NutritionPerServing | None:
    if schema is None:
        return None
    return NutritionPerServing(
        serving_size=schema.serving_size,
        calories_kcal=_to_decimal(schema.calories_kcal),
        sugars_g=_to_decimal(schema.sugars_g),
        added_sugars_g=_to_decimal(schema.added_sugars_g),
        sodium_mg=_to_decimal(schema.sodium_mg),
        saturated_fat_g=_to_decimal(schema.saturated_fat_g),
        fiber_g=_to_decimal(schema.fiber_g),
        protein_g=_to_decimal(schema.protein_g),
    )


def _to_kind_literal(value: str) -> IngredientKindLiteral:
    if value == "alimento":
        return "alimento"
    if value == "nutriente":
        return "nutriente"
    if value == "ingrediente_culinario":
        return "ingrediente_culinario"
    if value == "colorante":
        return "colorante"
    if value == "conservante":
        return "conservante"
    if value == "edulcorante":
        return "edulcorante"
    if value == "emulsionante":
        return "emulsionante"
    if value == "riesgoso":
        return "riesgoso"
    return "aditivo"


def _to_verdict_literal(value: str) -> NutritiousVerdictLiteral:
    if value == "nutritivo":
        return "nutritivo"
    if value == "poco_nutritivo":
        return "poco_nutritivo"
    return "moderado"


def _explanation_to_schema(explanation: ProductExplanation) -> ProductExplanationSchema:
    return ProductExplanationSchema(
        product_id=explanation.product_id,
        product_name=explanation.product_name,
        is_nutritious_verdict=_to_verdict_literal(explanation.is_nutritious_verdict),
        summary=explanation.summary,
        positive_factors=list(explanation.positive_factors),
        negative_factors=list(explanation.negative_factors),
        allergen_alerts=[
            AllergenAlertSchema(
                allergen=alert.allergen,
                label=alert.label,
                triggered_by=list(alert.triggered_by),
                precautions=list(alert.precautions),
            )
            for alert in explanation.allergen_alerts
        ],
        ingredient_explanations=[
            IngredientExplanationSchema(
                raw_name=item.raw_name,
                canonical_name=item.canonical_name,
                kind=_to_kind_literal(item.kind),
                is_nutritious=item.is_nutritious,
                nutritional_value=item.nutritional_value,
                why_explanation=item.why_explanation,
                allergens=list(item.allergens),
                allergy_precautions=list(item.allergy_precautions),
                health_effects=item.health_effects,
                source=item.source,
                known=item.known,
            )
            for item in explanation.ingredient_explanations
        ],
    )


@router.get("/products/{product_id}/explanation", response_model=ProductExplanationSchema)
async def get_product_explanation(
    product_id: str,
    _user_id: str = Depends(get_token_user_id),
    use_case: ExplainProduct = Depends(get_explain_product),
) -> ProductExplanationSchema:
    explanation = await use_case.execute_for_product(product_id)
    return _explanation_to_schema(explanation)


@router.post("/ingredients/explain", response_model=ProductExplanationSchema)
async def explain_ingredients(
    payload: ExplainIngredientsRequest,
    _user_id: str = Depends(get_token_user_id),
    use_case: ExplainProduct = Depends(get_explain_product),
) -> ProductExplanationSchema:
    explanation = use_case.execute_for_ingredients(
        product_name=payload.product_name,
        ingredients=payload.ingredients,
        nutrition=_nutrition_from_schema(payload.nutrition),
    )
    return _explanation_to_schema(explanation)
