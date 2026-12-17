"""Migración inicial Etapa 2: users, products, posts, comments, likes.

revision: 0001 · crear todas las tablas del núcleo social.

Índices requeridos:
- posts(created_at DESC, id DESC) para keyset del feed.
- comments(post_id, created_at DESC, id DESC) para keyset de comentarios.
- likes PRIMARY KEY (user_id, post_id) → UNIQUE user+post (like idempotente).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=25), primary_key=True),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("username", sa.String(length=20), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "products",
        sa.Column("id", sa.String(length=25), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("brand", sa.String(length=200), nullable=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_products_fingerprint", "products", ["fingerprint"], unique=True)

    op.create_table(
        "posts",
        sa.Column("id", sa.String(length=25), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(length=25),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("image_id", sa.String(length=25), nullable=True),
        sa.Column(
            "product_id",
            sa.String(length=25),
            sa.ForeignKey("products.id"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_posts_user_id", "posts", ["user_id"])
    op.create_index(
        "ix_posts_created_at_id",
        "posts",
        [sa.text("created_at DESC"), sa.text("id DESC")],
    )

    op.create_table(
        "comments",
        sa.Column("id", sa.String(length=25), primary_key=True),
        sa.Column(
            "post_id",
            sa.String(length=25),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id", sa.String(length=25), sa.ForeignKey("users.id"), nullable=False
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_comments_user_id", "comments", ["user_id"])
    op.create_index(
        "ix_comments_post_created",
        "comments",
        [sa.text("post_id"), sa.text("created_at DESC"), sa.text("id DESC")],
    )

    op.create_table(
        "likes",
        sa.Column(
            "user_id", sa.String(length=25), sa.ForeignKey("users.id"), primary_key=True
        ),
        sa.Column(
            "post_id",
            sa.String(length=25),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_likes_post_id", "likes", ["post_id"])


def downgrade() -> None:
    op.drop_table("likes")
    op.drop_table("comments")
    op.drop_table("posts")
    op.drop_table("products")
    op.drop_table("users")
