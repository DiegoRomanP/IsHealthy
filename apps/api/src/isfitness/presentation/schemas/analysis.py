from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from isfitness.presentation.schemas.common import ISODateTime

RecognitionSourceLiteral = Literal[
    "cache",
    "barcode",
    "visual",
    "ocr_fast",
    "ocr_vlm",
    "manual",
    "open_food_facts",
]
VerificationStatusLiteral = Literal["unverified", "community_verified", "disputed"]
AnalysisJobStatusLiteral = Literal[
    "queued",
    "processing",
    "needs_confirmation",
    "completed",
    "failed",
]


class NutritionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    serving_size: str | None = None
    calories_kcal: float | None = None
    sugars_g: float | None = None
    added_sugars_g: float | None = None
    sodium_mg: float | None = None
    saturated_fat_g: float | None = None
    fiber_g: float | None = None
    protein_g: float | None = None


class AnalysisIngredientSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    matched: bool
    harm_score: int | None = None
    category: str | None = None
    description: str | None = None


class AnalysisWarningSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str
    code: str
    message: str


class ClaimAlertSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    severity: Literal["low", "medium", "high"]
    claim_detected: str
    evidence: list[str]
    explanation: str


class VisualCandidateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    name: str
    brand: str | None = None
    score: int | None = None
    classification: str | None = None
    similarity: float
    image_id: str | None = None


class AnalysisJobSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    status: AnalysisJobStatusLiteral
    image_id: str
    barcode: str | None = None
    result_product_id: str | None = None
    candidates: list[VisualCandidateSchema] = Field(default_factory=list)
    ocr_provider: str | None = None
    latency_ms: int | None = None
    error_code: str | None = None
    created_at: ISODateTime
    updated_at: ISODateTime


class AnalysisProductRefSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    brand: str | None = None


class AnalysisSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fingerprint: str
    product: AnalysisProductRefSchema
    ingredients: list[AnalysisIngredientSchema]
    nutrition: NutritionSchema
    score: int
    classification: str
    warnings: list[AnalysisWarningSchema]
    claim_alerts: list[ClaimAlertSchema] = Field(default_factory=list)
    nova_group: int | None = None
    barcode: str | None = None
    category: str | None = None
    recognition_source: RecognitionSourceLiteral = "ocr_fast"
    confidence: float | None = None
    requires_confirmation: bool = False
    disclaimer: str | None = None
    verification_status: VerificationStatusLiteral = "unverified"


class AnalysisResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    analysis: AnalysisSchema
    cached: bool
    candidates: list[VisualCandidateSchema] = Field(default_factory=list)
    job_id: str | None = None
    status: str | None = None


class ConfirmVisualMatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["confirm", "force_ocr"]
    product_id: str | None = None


class ConfirmVisualMatchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job: AnalysisJobSchema
    analysis: AnalysisResponse | None = None
