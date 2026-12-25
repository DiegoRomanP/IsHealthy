from __future__ import annotations

from collections.abc import Sequence

from isfitness.application.errors import NotFoundError
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.knowledge.explainer import explain_product
from isfitness.domain.knowledge.loader import load_default_knowledge_base
from isfitness.domain.knowledge.models import (
    IngredientKnowledgeEntry,
    ProductExplanation,
)
from isfitness.domain.ports.repositories import ProductRepository


class ExplainProduct:
    def __init__(
        self,
        products: ProductRepository,
        kb: Sequence[IngredientKnowledgeEntry] | None = None,
    ) -> None:
        self._products = products
        self._kb = kb if kb is not None else load_default_knowledge_base()

    async def execute_for_product(self, product_id: str) -> ProductExplanation:
        product = await self._products.get(product_id)
        if product is None:
            raise NotFoundError("Producto no encontrado")
        raw_ingredients = tuple(match.text for match in product.ingredients)
        return explain_product(
            product_id=product.id,
            product_name=product.name,
            raw_ingredients=raw_ingredients,
            matches=product.ingredients,
            nutrition=product.nutrition,
            score=product.score,
            classification=product.classification,
            claim_alerts=product.claim_alerts,
            nova_group=product.nova_group,
            kb=self._kb,
        )

    def execute_for_ingredients(
        self,
        *,
        product_name: str,
        ingredients: Sequence[str],
        nutrition: NutritionPerServing | None = None,
    ) -> ProductExplanation:
        cleaned = tuple(item.strip() for item in ingredients if item.strip())
        return explain_product(
            product_id=None,
            product_name=product_name,
            raw_ingredients=cleaned,
            matches=None,
            nutrition=nutrition,
            score=None,
            classification=None,
            claim_alerts=None,
            nova_group=None,
            kb=self._kb,
        )
