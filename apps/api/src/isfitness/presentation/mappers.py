from __future__ import annotations

from isfitness.application.dtos import (
    AlternativesDTO,
    AnalysisDTO,
    AnalysisJobDTO,
    CommentDTO,
    PostDTO,
    ProductsPage,
    VerificationSummaryDTO,
)
from isfitness.domain.entities.product import Product
from isfitness.presentation.schemas.analysis import (
    AnalysisIngredientSchema,
    AnalysisJobSchema,
    AnalysisProductRefSchema,
    AnalysisResponse,
    AnalysisSchema,
    AnalysisWarningSchema,
    ClaimAlertSchema,
    NutritionSchema,
    VisualCandidateSchema,
)
from isfitness.presentation.schemas.comments import CommentSchema
from isfitness.presentation.schemas.common import UserRefSchema
from isfitness.presentation.schemas.posts import PostSchema, ProductRefSchema
from isfitness.presentation.schemas.products import (
    AlternativesResponse,
    ProductSchema,
    ProductSummarySchema,
    ProductsListResponse,
    VerificationSummaryResponse,
)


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


def _claim_alert_schema(alert) -> ClaimAlertSchema:
    return ClaimAlertSchema(
        code=alert.code,
        severity=alert.severity,
        claim_detected=alert.claim_detected,
        evidence=list(alert.evidence),
        explanation=alert.explanation,
    )


def _visual_candidate_schema(candidate) -> VisualCandidateSchema:
    return VisualCandidateSchema(
        product_id=candidate.product_id,
        name=candidate.name,
        brand=candidate.brand,
        score=candidate.score,
        classification=candidate.classification,
        similarity=candidate.similarity,
        image_id=candidate.image_id,
    )


def _product_ref_schema(product) -> ProductRefSchema | None:
    if product is None:
        return None
    return ProductRefSchema(
        id=product.id,
        name=product.name,
        brand=product.brand,
        score=product.score,
        classification=product.classification,
    )


def post_to_schema(dto: PostDTO) -> PostSchema:
    return PostSchema(
        id=dto.id,
        user=UserRefSchema(id=dto.user.id, username=dto.user.username),
        content=dto.content,
        image_id=dto.image_id,
        product=_product_ref_schema(dto.product),
        comments_count=dto.comments_count,
        likes_count=dto.likes_count,
        liked_by_me=dto.liked_by_me,
        created_at=dto.created_at,
        post_type=dto.post_type,
        alternative_product=_product_ref_schema(dto.alternative_product),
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
            claim_alerts=[_claim_alert_schema(a) for a in dto.claim_alerts],
            nova_group=dto.nova_group,
            barcode=dto.barcode,
            category=dto.category,
            recognition_source=dto.recognition_source,
            confidence=dto.confidence,
            requires_confirmation=dto.requires_confirmation,
            disclaimer=dto.disclaimer,
            verification_status=dto.verification_status,
        ),
        cached=dto.cached,
        candidates=[_visual_candidate_schema(c) for c in dto.candidates],
        job_id=dto.job_id,
        status=dto.status,
    )


def analysis_job_to_schema(dto: AnalysisJobDTO) -> AnalysisJobSchema:
    return AnalysisJobSchema(
        id=dto.id,
        status=dto.status,
        image_id=dto.image_id,
        barcode=dto.barcode,
        result_product_id=dto.result_product_id,
        candidates=[_visual_candidate_schema(c) for c in dto.candidates],
        ocr_provider=dto.ocr_provider,
        latency_ms=dto.latency_ms,
        error_code=dto.error_code,
        created_at=dto.created_at,
        updated_at=dto.updated_at,
    )


def verification_summary_to_schema(
    dto: VerificationSummaryDTO,
) -> VerificationSummaryResponse:
    return VerificationSummaryResponse(
        status=dto.status,
        confirms_count=dto.confirms_count,
        disputes_count=dto.disputes_count,
        user_verdict=dto.user_verdict,
    )


def alternatives_to_schema(dto: AlternativesDTO) -> AlternativesResponse:
    return AlternativesResponse(
        alternatives=[
            ProductSummarySchema(
                id=p.id,
                name=p.name,
                brand=p.brand,
                score=p.score,
                classification=p.classification,
            )
            for p in dto.alternatives
        ]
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
        barcode=product.barcode,
        category=product.category,
        nova_group=product.nova_group,
        front_claims=list(product.front_claims),
        claim_alerts=[_claim_alert_schema(a) for a in product.claim_alerts],
        verification_status=product.verification_status,
        image_id=product.image_id,
    )


def products_page_to_schema(page: ProductsPage) -> ProductsListResponse:
    return ProductsListResponse(
        products=[
            ProductSummarySchema(
                id=p.id,
                name=p.name,
                brand=p.brand,
                score=p.score,
                classification=p.classification,
            )
            for p in page.products
        ],
        next_cursor=page.next_cursor,
    )
