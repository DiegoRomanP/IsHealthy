"""Router products: GET /api/v1/products/{id} · GET /api/v1/products?q= (§10)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from isfitness.application.use_cases.get_product import GetProduct
from isfitness.application.use_cases.search_products import SearchProducts
from isfitness.presentation.dependencies import (
    get_get_product,
    get_search_products,
    get_token_user_id,
)
from isfitness.presentation.mappers import product_to_schema, products_page_to_schema
from isfitness.presentation.schemas.products import ProductResponse, ProductsListResponse

router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=ProductsListResponse)
async def search_products(
    q: str | None = Query(None, max_length=200),
    cursor: str | None = Query(None),
    limit: int = Query(20, ge=1, le=50),
    _user_id: str = Depends(get_token_user_id),
    search: SearchProducts = Depends(get_search_products),
) -> ProductsListResponse:
    page = await search.execute(query=q, cursor=cursor, limit=limit)
    return products_page_to_schema(page)


@router.get("/{product_id}", response_model=ProductResponse)
async def get_product(
    product_id: str,
    _user_id: str = Depends(get_token_user_id),
    get_product_use_case: GetProduct = Depends(get_get_product),
) -> ProductResponse:
    product = await get_product_use_case.execute(product_id)
    return ProductResponse(product=product_to_schema(product))
