from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.add_column("products", sa.Column("barcode", sa.String(length=32), nullable=True))
    op.add_column("products", sa.Column("category", sa.String(length=64), nullable=True))
    op.add_column("products", sa.Column("nova_group", sa.SmallInteger(), nullable=True))
    op.add_column(
        "products",
        sa.Column(
            "front_claims",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default="{}",
        ),
    )
    op.add_column(
        "products",
        sa.Column(
            "claim_alerts",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "products",
        sa.Column(
            "verification_status",
            sa.String(length=24),
            nullable=False,
            server_default="unverified",
        ),
    )
    op.add_column(
        "products",
        sa.Column("ocr_confidence", sa.Numeric(precision=4, scale=3), nullable=True),
    )
    op.add_column(
        "products",
        sa.Column(
            "recognition_source",
            sa.String(length=16),
            nullable=False,
            server_default="ocr_fast",
        ),
    )
    op.add_column("products", sa.Column("image_id", sa.String(length=25), nullable=True))

    op.create_check_constraint(
        "ck_products_nova_group",
        "products",
        "nova_group IS NULL OR (nova_group BETWEEN 1 AND 4)",
    )
    op.create_check_constraint(
        "ck_products_verification_status",
        "products",
        "verification_status IN ('unverified', 'community_verified', 'disputed')",
    )
    op.create_check_constraint(
        "ck_products_recognition_source",
        "products",
        "recognition_source IN ('cache', 'barcode', 'visual', 'ocr_fast', 'ocr_vlm', 'manual', 'open_food_facts')",
    )

    op.create_index(
        "ix_products_barcode",
        "products",
        ["barcode"],
        unique=True,
        postgresql_where=sa.text("barcode IS NOT NULL"),
    )
    op.create_index(
        "ix_products_category_score",
        "products",
        ["category", sa.text("score DESC")],
    )
    op.create_index(
        "ix_products_front_claims",
        "products",
        ["front_claims"],
        postgresql_using="gin",
    )

    op.create_table(
        "product_visual_embeddings",
        sa.Column("id", sa.String(length=25), primary_key=True),
        sa.Column(
            "product_id",
            sa.String(length=25),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("image_id", sa.String(length=25), nullable=False),
        sa.Column("phash", sa.BigInteger(), nullable=False),
        sa.Column(
            "view_type",
            sa.String(length=16),
            nullable=False,
            server_default="front",
        ),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.execute(
        "ALTER TABLE product_visual_embeddings ADD COLUMN embedding vector(768) NOT NULL"
    )
    op.create_index(
        "ix_pve_product_id", "product_visual_embeddings", ["product_id"]
    )
    op.create_index("ix_pve_phash", "product_visual_embeddings", ["phash"])
    op.execute(
        "CREATE INDEX ix_pve_embedding_hnsw "
        "ON product_visual_embeddings "
        "USING hnsw (embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_pve_embedding_hnsw")
    op.drop_index("ix_pve_phash", table_name="product_visual_embeddings")
    op.drop_index("ix_pve_product_id", table_name="product_visual_embeddings")
    op.drop_table("product_visual_embeddings")

    op.drop_index("ix_products_front_claims", table_name="products")
    op.drop_index("ix_products_category_score", table_name="products")
    op.drop_index("ix_products_barcode", table_name="products")

    op.drop_constraint("ck_products_recognition_source", "products", type_="check")
    op.drop_constraint("ck_products_verification_status", "products", type_="check")
    op.drop_constraint("ck_products_nova_group", "products", type_="check")

    op.drop_column("products", "image_id")
    op.drop_column("products", "recognition_source")
    op.drop_column("products", "ocr_confidence")
    op.drop_column("products", "verification_status")
    op.drop_column("products", "claim_alerts")
    op.drop_column("products", "front_claims")
    op.drop_column("products", "nova_group")
    op.drop_column("products", "category")
    op.drop_column("products", "barcode")
