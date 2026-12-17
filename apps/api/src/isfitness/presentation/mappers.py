"""Mapeo DTO (application) → schema (presentation)."""
from __future__ import annotations

from isfitness.application.dtos import AnalysisDTO, CommentDTO, PostDTO, ProductsPage
from isfitness.domain.entities.product import Product
from isfitness.presentation.schemas.analysis import (
    AnalysisIngredientSchema,
    AnalysisProductRefSchema,
    AnalysisResponse,
    AnalysisSchema,
    AnalysisWarningSchema,
    NutritionSchema,
)
from isfitness.presentation.schemas.comments import CommentSchema
from isfitness.presentation.schemas.posts import PostSchema, ProductRefSchema
from isfitness.presentation.schemas.products import (
    ProductSchema,
    ProductSummarySchema,
    ProductsListResponse,
)
from isfitness.presentation.schemas.common import UserRefSchema


def _nutrition_schema(nutrition) -> NutritionSchema:
    return NutritionSchema(
        serving_size=nutrition.serving_size if nutrition else None,
        calories_kcal=nutrition.calories_kcal if nutrition else None,
        sugars_g=nutrition.sugars_g if nutrition else None,
        added_sugars_g=nutrition.added_sugars_g if nutrition else None,
        sodium_mg=nutrition.sodium_mg if nutrition else None,
        saturated_fat_g=nutrition.saturated_fat_g if nutrition else None,
        fiber_g=nutrition.fiber_g if nutrition else None,
        protein_g=nutrition.protein_g if nutrition else None,
    )


def post_to_schema(dto: PostDTO) -> PostSchema:
    return PostSchema(
        id=dto.id,
        user=UserRefSchema(id=dto.user.id, username=dto.user.username),
        content=dto.content,
        image_id=dto.image_id,
        product=(
            ProductRefSchema(
                id=dto.product.id,
                name=dto.product.name,
                brand=dto.product.brand,
                score=dto.product.score,
                classification=dto.product.classification,
            )
            if dto.product
            else None
        ),
        comments_count=dto.comments_count,
        likes_count=dto.likes_count,
        liked_by_me=dto.liked_by_me,
        created_at=dto.created_at,
    )


def comment_to_schema(dto: CommentDTO) -> CommentSchema:
    return CommentSchema(
        id=dto.id,
        post_id=dto.post_id,
        user=UserRefSchema(id=dto.user.id, username=dto.user.username),
        content=dto.content,
        created_at=dto.created_at,
    )


def analysis_to_schema(dto: AnalysisDTO) -> AnalysisResponse:
    return AnalysisResponse(
        analysis=AnalysisSchema(
            fingerprint=dto.fingerprint,
            product=AnalysisProductRefSchema(
                id=dto.product.id, name=dto.product.name, brand=dto.product.brand
            ),
            ingredients=[
                AnalysisIngredientSchema(
                    name=i.name,
                    matched=i.matched,
                    harm_score=i.harm_score,
                    category=i.category,
                    description=i.description,
                )
                for i in dto.ingredients
            ],
            nutrition=NutritionSchema(
                serving_size=dto.nutrition.serving_size,
                calories_kcal=dto.nutrition.calories_kcal,
                sugars_g=dto.nutrition.sugars_g,
                added_sugars_g=dto.nutrition.added_sugars_g,
                sodium_mg=dto.nutrition.sodium_mg,
                saturated_fat_g=dto.nutrition.saturated_fat_g,
                fiber_g=dto.nutrition.fiber_g,
                protein_g=dto.nutrition.protein_g,
            ),
            score=dto.score,
            classification=dto.classification,
            warnings=[
                AnalysisWarningSchema(type=w.type, code=w.code, message=w.message)
                for w in dto.warnings
            ],
        ),
        cached=dto.cached,
    )


def product_to_schema(product: Product) -> ProductSchema:
    return ProductSchema(
        id=product.id,
        name=product.name,
        brand=product.brand,
        fingerprint=f"sha256:{product.fingerprint}" if product.fingerprint else "",
        score=product.score,
        classification=product.classification,
        nutrition=_nutrition_schema(product.nutrition),
        warnings=[
            AnalysisWarningSchema(type=w.type, code=w.code, message=w.message)
            for w in product.warnings
        ],
        analysis_count=product.analysis_count,
        created_at=product.created_at,
    )


def products_page_to_schema(page: ProductsPage) -> ProductsListResponse:
    return ProductsListResponse(
        products=[
            ProductSummarySchema(
                id=p.id, name=p.name, brand=p.brand,
                score=p.score, classification=p.classification,
            )
            for p in page.products
        ],
        next_cursor=page.next_cursor,
    )
