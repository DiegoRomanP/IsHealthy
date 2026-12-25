"""Modelos SQLAlchemy 2.0 (async) — espejo de las entidades de dominio.

Índices requeridos: posts(created_at DESC, id DESC), comments(post_id,
created_at DESC, id DESC), likes UNIQUE(user_id, post_id).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, text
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
    """Producto canónico deduplicado por fingerprint; el análisis puebla
    score/classification/nutrition/ingredients/warnings (Etapa 3)."""

    __tablename__ = "products"
    __table_args__ = (
        Index("ix_products_name", "name"),
        Index("ix_products_brand", "brand"),
        # Recientes (GET /products sin q): keyset (created_at DESC, id DESC).
        Index(
            "ix_products_created_at_id",
            text("created_at DESC"),
            text("id DESC"),
        ),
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


class IngredientORM(Base):
    """Tabla de ingredientes versionada (.docs/backend/scoring.md §5). Solo lectura."""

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
        Index("ix_posts_created_at_id", text("created_at DESC"), text("id DESC")),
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
