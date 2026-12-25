from __future__ import annotations

from isfitness.application.dtos import (
    AnalysisDTO,
    AnalysisIngredientDTO,
    AnalysisJobDTO,
    AnalysisProductRefDTO,
    AnalysisWarningDTO,
    ClaimAlertDTO,
    CommentDTO,
    NutritionDTO,
    PostDTO,
    ProductRefDTO,
    UserRefDTO,
    VisualCandidateDTO,
)
from isfitness.domain.entities.analysis_job import AnalysisJob
from isfitness.domain.entities.comment import Comment
from isfitness.domain.entities.post import Post
from isfitness.domain.entities.product import Product
from isfitness.domain.entities.user import User, UserRef


def product_ref(product: Product | None) -> ProductRefDTO | None:
    if product is None:
        return None
    return ProductRefDTO(
        id=product.id,
        name=product.name,
        brand=product.brand,
        score=product.score,
        classification=product.classification,
    )


def build_analysis_dto(product: Product, *, cached: bool) -> AnalysisDTO:
    nutrition = product.nutrition
    return AnalysisDTO(
        fingerprint=f"sha256:{product.fingerprint}" if product.fingerprint else "",
        product=AnalysisProductRefDTO(
            id=product.id, name=product.name, brand=product.brand
        ),
        ingredients=[
            AnalysisIngredientDTO(
                name=m.text,
                matched=m.matched,
                harm_score=m.harm_score,
                category=m.category,
                description=m.description,
            )
            for m in product.ingredients
        ],
        nutrition=NutritionDTO(
            serving_size=nutrition.serving_size if nutrition else None,
            calories_kcal=nutrition.calories_kcal if nutrition else None,
            sugars_g=nutrition.sugars_g if nutrition else None,
            added_sugars_g=nutrition.added_sugars_g if nutrition else None,
            sodium_mg=nutrition.sodium_mg if nutrition else None,
            saturated_fat_g=nutrition.saturated_fat_g if nutrition else None,
            fiber_g=nutrition.fiber_g if nutrition else None,
            protein_g=nutrition.protein_g if nutrition else None,
        ),
        score=product.score if product.score is not None else 0,
        classification=product.classification or "",
        warnings=[
            AnalysisWarningDTO(type=w.type, code=w.code, message=w.message)
            for w in product.warnings
        ],
        cached=cached,
        claim_alerts=[
            ClaimAlertDTO(
                code=a.code,
                severity=a.severity,
                claim_detected=a.claim_detected,
                evidence=list(a.evidence),
                explanation=a.explanation,
            )
            for a in product.claim_alerts
        ],
        nova_group=product.nova_group,
        barcode=product.barcode,
        category=product.category,
        front_claims=list(product.front_claims),
        verification_status=product.verification_status,
        ocr_confidence=product.ocr_confidence,
        recognition_source=product.recognition_source,
        image_id=product.image_id,
    )


def build_analysis_job_dto(job: AnalysisJob) -> AnalysisJobDTO:
    return AnalysisJobDTO(
        id=job.id,
        status=job.status,
        image_id=job.image_id,
        barcode=job.barcode,
        result_product_id=job.result_product_id,
        candidates=[
            VisualCandidateDTO(
                product_id=c.product_id,
                name=c.name,
                brand=c.brand,
                score=c.score,
                classification=c.classification,
                similarity=c.similarity,
                image_id=c.image_id,
            )
            for c in job.candidate_products
        ],
        ocr_provider=job.ocr_provider,
        latency_ms=job.latency_ms,
        error_code=job.error_code,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


def build_post_dto(
    post: Post,
    author: User | UserRef | None,
    product: Product | None,
    comments_count: int,
    likes_count: int,
    liked_by_me: bool,
    alternative_product: Product | None = None,
) -> PostDTO:
    return PostDTO(
        id=post.id,
        user=UserRefDTO(id=post.user_id, username=author.username if author else ""),
        content=post.content,
        image_id=post.image_id,
        product=product_ref(product),
        comments_count=comments_count,
        likes_count=likes_count,
        liked_by_me=liked_by_me,
        created_at=post.created_at,
        post_type=post.post_type,
        alternative_product=product_ref(alternative_product),
    )


def build_comment_dto(comment: Comment, author: User | UserRef | None) -> CommentDTO:
    return CommentDTO(
        id=comment.id,
        post_id=comment.post_id,
        user=UserRefDTO(id=comment.user_id, username=author.username if author else ""),
        content=comment.content,
        created_at=comment.created_at,
    )
