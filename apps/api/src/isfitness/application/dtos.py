"""DTOs Pydantic v2 de entrada/salida de casos de uso (.docs/backend/api.md §3)."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class UserRefDTO(BaseModel):
    id: str
    username: str


class UserDTO(BaseModel):
    id: str
    email: str
    username: str
    created_at: datetime


class AuthResult(BaseModel):
    user: UserDTO
    token: str


class ProductRefDTO(BaseModel):
    """Placeholder: score/classification llegan con la etapa de análisis."""

    id: str
    name: str
    brand: str | None = None
    score: int | None = None
    classification: str | None = None


class PostDTO(BaseModel):
    id: str
    user: UserRefDTO
    content: str | None
    image_id: str | None
    product: ProductRefDTO | None
    comments_count: int
    likes_count: int
    liked_by_me: bool
    created_at: datetime


class FeedPage(BaseModel):
    posts: list[PostDTO]
    next_cursor: str | None


class CommentDTO(BaseModel):
    id: str
    post_id: str
    user: UserRefDTO
    content: str
    created_at: datetime


class NutritionDTO(BaseModel):
    """Tabla nutricional por porción (.docs/backend/api.md §9)."""

    model_config = ConfigDict(extra="forbid")

    serving_size: str | None = None
    calories_kcal: Decimal | None = None
    sugars_g: Decimal | None = None
    added_sugars_g: Decimal | None = None
    sodium_mg: Decimal | None = None
    saturated_fat_g: Decimal | None = None
    fiber_g: Decimal | None = None
    protein_g: Decimal | None = None


class AnalysisIngredientDTO(BaseModel):
    """Ingrediente tal como aparece en el envase + su match en la tabla."""

    name: str
    matched: bool
    harm_score: int | None = None
    category: str | None = None
    description: str | None = None


class AnalysisWarningDTO(BaseModel):
    type: str  # ingredient | nutrient
    code: str
    message: str


class AnalysisProductRefDTO(BaseModel):
    id: str
    name: str
    brand: str | None = None


class AnalysisDTO(BaseModel):
    """Respuesta completa de POST /api/v1/analysis (.docs/backend/api.md §9)."""

    fingerprint: str
    product: AnalysisProductRefDTO
    ingredients: list[AnalysisIngredientDTO]
    nutrition: NutritionDTO
    score: int
    classification: str
    warnings: list[AnalysisWarningDTO]
    cached: bool


class ProductSummaryDTO(BaseModel):
    """Item de GET /api/v1/products (.docs/backend/api.md §10)."""

    id: str
    name: str
    brand: str | None = None
    score: int | None = None
    classification: str | None = None


class ProductsPage(BaseModel):
    products: list[ProductSummaryDTO]
    next_cursor: str | None


class ProductDTO(BaseModel):
    """Producto completo de GET /api/v1/products/{id} (.docs/backend/api.md §10)."""

    id: str
    name: str
    brand: str | None = None
    fingerprint: str
    score: int | None = None
    classification: str | None = None
    nutrition: NutritionDTO | None = None
    warnings: list[AnalysisWarningDTO]
    analysis_count: int
    created_at: datetime


class CommentsPage(BaseModel):
    comments: list[CommentDTO]
    next_cursor: str | None


class LikeResult(BaseModel):
    post_id: str
    likes_count: int
    liked_by_me: bool
