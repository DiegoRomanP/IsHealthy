"""GetProduct — GET /api/v1/products/{id} (.docs/backend/api.md §10)."""
from __future__ import annotations

from isfitness.application.errors import NotFoundError
from isfitness.domain.entities.product import Product
from isfitness.domain.ports.repositories import ProductRepository


class GetProduct:
    def __init__(self, products: ProductRepository) -> None:
        self._products = products

    async def execute(self, product_id: str) -> Product:
        product = await self._products.get(product_id)
        if product is None:
            raise NotFoundError("Producto no encontrado")
        return product
