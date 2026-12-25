from __future__ import annotations

from isfitness.application.dtos import AlternativesDTO, ProductRefDTO
from isfitness.application.errors import NotFoundError
from isfitness.domain.ports.repositories import ProductRepository


class GetProductAlternatives:
    def __init__(self, products: ProductRepository) -> None:
        self._products = products

    async def execute(self, product_id: str, *, limit: int = 10) -> AlternativesDTO:
        product = await self._products.get(product_id)
        if product is None:
            raise NotFoundError("Producto no encontrado")
        if product.category is None:
            return AlternativesDTO(alternatives=[])
        rows = await self._products.list_alternatives(
            category=product.category,
            min_score=(product.score or 0) + 1,
            exclude_product_id=product.id,
            limit=limit,
        )
        return AlternativesDTO(
            alternatives=[
                ProductRefDTO(
                    id=row.id,
                    name=row.name,
                    brand=row.brand,
                    score=row.score,
                    classification=row.classification,
                )
                for row in rows
            ]
        )
