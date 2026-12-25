from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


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


class ClaimAlertDTO(BaseModel):
    code: str
    severity: str
    claim_detected: str
    evidence: list[str]
    explanation: str


class VisualCandidateDTO(BaseModel):
    product_id: str
    name: str
    brand: str | None = None
    score: int | None = None
    classification: str | None = None
    similarity: float
    image_id: str | None = None


class VerificationSummaryDTO(BaseModel):
    status: str
    confirms_count: int
    disputes_count: int
    user_verdict: str | None = None


class AnalysisJobDTO(BaseModel):
    id: str
    status: str
    image_id: str
    barcode: str | None = None
    result_product_id: str | None = None
    candidates: list[VisualCandidateDTO] = Field(default_factory=list)
    ocr_provider: str | None = None
    latency_ms: int | None = None
    error_code: str | None = None
    created_at: datetime
    updated_at: datetime


class ProductRefDTO(BaseModel):
    id: str
    name: str
    brand: str | None = None
    score: int | None = None
    classification: str | None = None


class AlternativesDTO(BaseModel):
    alternatives: list[ProductRefDTO]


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
    post_type: str = "discovery"
    alternative_product: ProductRefDTO | None = None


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
    name: str
    matched: bool
    harm_score: int | None = None
    category: str | None = None
    description: str | None = None


class AnalysisWarningDTO(BaseModel):
    type: str
    code: str
    message: str


class AnalysisProductRefDTO(BaseModel):
    id: str
    name: str
    brand: str | None = None


class AnalysisDTO(BaseModel):
    fingerprint: str
    product: AnalysisProductRefDTO
    ingredients: list[AnalysisIngredientDTO]
    nutrition: NutritionDTO
    score: int
    classification: str
    warnings: list[AnalysisWarningDTO]
    cached: bool
    claim_alerts: list[ClaimAlertDTO] = Field(default_factory=list)
    nova_group: int | None = None
    barcode: str | None = None
    category: str | None = None
    front_claims: list[str] = Field(default_factory=list)
    verification_status: str = "unverified"
    ocr_confidence: float | None = None
    recognition_source: str = "ocr_fast"
    image_id: str | None = None
    confidence: float | None = None
    requires_confirmation: bool = False
    disclaimer: str | None = None
    candidates: list[VisualCandidateDTO] = Field(default_factory=list)
    job_id: str | None = None
    status: str | None = None


class ProductSummaryDTO(BaseModel):
    id: str
    name: str
    brand: str | None = None
    score: int | None = None
    classification: str | None = None


class ProductsPage(BaseModel):
    products: list[ProductSummaryDTO]
    next_cursor: str | None


class ProductDTO(BaseModel):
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
    barcode: str | None = None
    category: str | None = None
    nova_group: int | None = None
    front_claims: list[str] = Field(default_factory=list)
    claim_alerts: list[ClaimAlertDTO] = Field(default_factory=list)
    verification_status: str = "unverified"
    ocr_confidence: float | None = None
    recognition_source: str = "ocr_fast"
    image_id: str | None = None


class CommentsPage(BaseModel):
    comments: list[CommentDTO]
    next_cursor: str | None


class LikeResult(BaseModel):
    post_id: str
    likes_count: int
    liked_by_me: bool
