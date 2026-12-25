from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from isfitness.application.use_cases.get_product import GetProduct
from isfitness.application.use_cases.get_product_alternatives import (
    GetProductAlternatives,
)
from isfitness.application.use_cases.search_products import SearchProducts
from isfitness.application.use_cases.verify_product import VerifyProduct
from isfitness.presentation.dependencies import (
    get_get_product,
    get_get_product_alternatives,
    get_search_products,
    get_token_user_id,
    get_verify_product,
)
from isfitness.presentation.mappers import (
    alternatives_to_schema,
    product_to_schema,
    products_page_to_schema,
    verification_summary_to_schema,
)
from isfitness.presentation.schemas.products import (
    AlternativesResponse,
    ProductResponse,
    ProductsListResponse,
    VerificationSummaryResponse,
    VerifyProductRequest,
)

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


@router.post("/{product_id}/verify", response_model=VerificationSummaryResponse)
async def verify_product(
    product_id: str,
    payload: VerifyProductRequest,
    user_id: str = Depends(get_token_user_id),
    verify_use_case: VerifyProduct = Depends(get_verify_product),
) -> VerificationSummaryResponse:
    dto = await verify_use_case.execute(
        actor_id=user_id,
        product_id=product_id,
        verdict=payload.verdict,
        notes=payload.notes,
        suggested_correction=payload.suggested_correction,
    )
    return verification_summary_to_schema(dto)


@router.get("/{product_id}/alternatives", response_model=AlternativesResponse)
async def get_product_alternatives(
    product_id: str,
    limit: int = Query(10, ge=1, le=50),
    _user_id: str = Depends(get_token_user_id),
    alternatives_use_case: GetProductAlternatives = Depends(
        get_get_product_alternatives
    ),
) -> AlternativesResponse:
    dto = await alternatives_use_case.execute(product_id, limit=limit)
    return alternatives_to_schema(dto)
