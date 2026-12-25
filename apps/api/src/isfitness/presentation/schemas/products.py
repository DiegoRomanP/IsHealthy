from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from isfitness.presentation.schemas.analysis import (
    AnalysisWarningSchema,
    ClaimAlertSchema,
    NutritionSchema,
    VerificationStatusLiteral,
)
from isfitness.presentation.schemas.common import ISODateTime

VerificationVerdictLiteral = Literal[
    "confirm",
    "dispute_ocr",
    "dispute_formula_changed",
    "wrong_product",
]


class ProductSummarySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    brand: str | None = None
    score: int | None = None
    classification: str | None = None


class ProductsListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    products: list[ProductSummarySchema]
    next_cursor: str | None = None


class AlternativesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alternatives: list[ProductSummarySchema]


class VerifyProductRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: VerificationVerdictLiteral
    notes: str | None = Field(default=None, max_length=1000)
    suggested_correction: dict[str, Any] | None = None


class VerificationSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: VerificationStatusLiteral
    confirms_count: int
    disputes_count: int
    user_verdict: VerificationVerdictLiteral | None = None


class ProductSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    brand: str | None = None
    fingerprint: str
    score: int | None = None
    classification: str | None = None
    nutrition: NutritionSchema | None = None
    warnings: list[AnalysisWarningSchema]
    analysis_count: int
    created_at: ISODateTime
    barcode: str | None = None
    category: str | None = None
    nova_group: int | None = None
    front_claims: list[str] = Field(default_factory=list)
    claim_alerts: list[ClaimAlertSchema] = Field(default_factory=list)
    verification_status: VerificationStatusLiteral = "unverified"
    image_id: str | None = None


class ProductResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product: ProductSchema
