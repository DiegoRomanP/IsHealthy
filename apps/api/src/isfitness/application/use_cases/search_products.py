"""SearchProducts — GET /api/v1/products?q=&cursor=&limit (.docs/backend/api.md §10).

Búsqueda por nombre/marca (substring case-insensitive); `q` vacío =
lista de productos recientes. Keyset (created_at DESC, id DESC) con
cursor opaco idéntico al del feed.
"""
from __future__ import annotations

from isfitness.application.cursor import decode_cursor, encode_cursor
from isfitness.application.dtos import ProductsPage, ProductSummaryDTO
from isfitness.domain.ports.repositories import CursorKey, ProductRepository


class SearchProducts:
    def __init__(self, products: ProductRepository) -> None:
        self._products = products

    async def execute(
        self, query: str | None, cursor: str | None, limit: int
    ) -> ProductsPage:
        key: CursorKey | None = decode_cursor(cursor) if cursor else None
        rows = await self._products.search(query, key, limit + 1)
        has_more = len(rows) > limit
        page = rows[:limit]
        next_cursor: str | None = None
        if has_more and page:
            last = page[-1]
            next_cursor = encode_cursor(last.created_at, last.id)
        return ProductsPage(
            products=[
                ProductSummaryDTO(
                    id=p.id, name=p.name, brand=p.brand, score=p.score,
                    classification=p.classification,
                )
                for p in page
            ],
            next_cursor=next_cursor,
        )
