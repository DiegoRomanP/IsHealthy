from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    pass


class UserORM(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(25), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    username: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class ProductORM(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(
            "nova_group IS NULL OR (nova_group BETWEEN 1 AND 4)",
            name="ck_products_nova_group",
        ),
        CheckConstraint(
            "verification_status IN ('unverified', 'community_verified', 'disputed')",
            name="ck_products_verification_status",
        ),
        CheckConstraint(
            "recognition_source IN ('cache', 'barcode', 'visual', 'ocr_fast', 'ocr_vlm', 'manual', 'open_food_facts')",
            name="ck_products_recognition_source",
        ),
        Index("ix_products_name", "name"),
        Index("ix_products_brand", "brand"),
        Index(
            "ix_products_created_at_id",
            text("created_at DESC"),
            text("id DESC"),
        ),
        Index(
            "ix_products_barcode",
            "barcode",
            unique=True,
            postgresql_where=text("barcode IS NOT NULL"),
        ),
        Index("ix_products_category_score", "category", text("score DESC")),
        Index("ix_products_front_claims", "front_claims", postgresql_using="gin"),
    )

    id: Mapped[str] = mapped_column(String(25), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(200), nullable=True)
    fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    classification: Mapped[str | None] = mapped_column(String(16), nullable=True)
    nutrition: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    ingredients: Mapped[list[dict] | None] = mapped_column(JSONB, nullable=True)
    warnings: Mapped[list[dict] | None] = mapped_column(JSONB, nullable=True)
    analysis_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    barcode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    nova_group: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    front_claims: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default="{}"
    )
    claim_alerts: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, server_default="unverified"
    )
    ocr_confidence: Mapped[Decimal | None] = mapped_column(
        Numeric(4, 3), nullable=True
    )
    recognition_source: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="ocr_fast"
    )
    image_id: Mapped[str | None] = mapped_column(String(25), nullable=True)


class IngredientORM(Base):
    __tablename__ = "ingredients"

    id: Mapped[str] = mapped_column(String(25), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    harm_score: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default=text(""))
    source: Mapped[str] = mapped_column(Text, nullable=False, server_default=text(""))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PostORM(Base):
    __tablename__ = "posts"
    __table_args__ = (
        CheckConstraint(
            "post_type IN ('warning', 'misleading_claim', 'review', 'alternative', 'discovery')",
            name="ck_posts_post_type",
        ),
        Index("ix_posts_created_at_id", text("created_at DESC"), text("id DESC")),
        Index(
            "ix_posts_type_created_id",
            "post_type",
            text("created_at DESC"),
            text("id DESC"),
        ),
    )

    id: Mapped[str] = mapped_column(String(25), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(25), ForeignKey("users.id"), nullable=False, index=True
    )
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_id: Mapped[str | None] = mapped_column(String(25), nullable=True)
    product_id: Mapped[str | None] = mapped_column(
        String(25), ForeignKey("products.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    post_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="discovery"
    )
    alternative_product_id: Mapped[str | None] = mapped_column(
        String(25), ForeignKey("products.id"), nullable=True
    )


class CommentORM(Base):
    __tablename__ = "comments"
    __table_args__ = (
        Index(
            "ix_comments_post_created",
            text("post_id"),
            text("created_at DESC"),
            text("id DESC"),
        ),
    )

    id: Mapped[str] = mapped_column(String(25), primary_key=True)
    post_id: Mapped[str] = mapped_column(
        String(25), ForeignKey("posts.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(
        String(25), ForeignKey("users.id"), nullable=False, index=True
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class LikeORM(Base):
    __tablename__ = "likes"
    __table_args__ = (Index("ix_likes_post_id", "post_id"),)

    user_id: Mapped[str] = mapped_column(
        String(25), ForeignKey("users.id"), primary_key=True
    )
    post_id: Mapped[str] = mapped_column(
        String(25), ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class ProductVisualEmbeddingORM(Base):
    __tablename__ = "product_visual_embeddings"
    __table_args__ = (
        Index("ix_pve_product_id", "product_id"),
        Index("ix_pve_phash", "phash"),
    )

    id: Mapped[str] = mapped_column(String(25), primary_key=True)
    product_id: Mapped[str] = mapped_column(
        String(25), ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    image_id: Mapped[str] = mapped_column(String(25), nullable=False)
    phash: Mapped[int] = mapped_column(BigInteger, nullable=False)
    view_type: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="front"
    )
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ProductVerificationORM(Base):
    __tablename__ = "product_verifications"
    __table_args__ = (
        CheckConstraint(
            "verdict IN ('confirm', 'dispute_ocr', 'dispute_formula_changed', 'wrong_product')",
            name="ck_product_verifications_verdict",
        ),
        Index("ix_pv_product_id", "product_id"),
    )

    user_id: Mapped[str] = mapped_column(
        String(25), ForeignKey("users.id"), primary_key=True
    )
    product_id: Mapped[str] = mapped_column(
        String(25), ForeignKey("products.id", ondelete="CASCADE"), primary_key=True
    )
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_correction: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AnalysisJobORM(Base):
    __tablename__ = "analysis_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'processing', 'needs_confirmation', 'completed', 'failed')",
            name="ck_analysis_jobs_status",
        ),
        Index("ix_analysis_jobs_user_created", "user_id", text("created_at DESC")),
    )

    id: Mapped[str] = mapped_column(String(25), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(25), ForeignKey("users.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    image_id: Mapped[str] = mapped_column(String(25), nullable=False)
    barcode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    result_product_id: Mapped[str | None] = mapped_column(
        String(25), ForeignKey("products.id"), nullable=True
    )
    candidate_products: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    ocr_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
