from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "posts",
        sa.Column(
            "post_type",
            sa.String(length=20),
            nullable=False,
            server_default="discovery",
        ),
    )
    op.add_column(
        "posts",
        sa.Column("alternative_product_id", sa.String(length=25), nullable=True),
    )
    op.create_foreign_key(
        "fk_posts_alternative_product_id",
        "posts",
        "products",
        ["alternative_product_id"],
        ["id"],
    )
    op.create_check_constraint(
        "ck_posts_post_type",
        "posts",
        "post_type IN ('warning', 'misleading_claim', 'review', 'alternative', 'discovery')",
    )
    op.create_index(
        "ix_posts_type_created_id",
        "posts",
        ["post_type", sa.text("created_at DESC"), sa.text("id DESC")],
    )

    op.create_table(
        "product_verifications",
        sa.Column(
            "user_id",
            sa.String(length=25),
            sa.ForeignKey("users.id"),
            primary_key=True,
        ),
        sa.Column(
            "product_id",
            sa.String(length=25),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("verdict", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("suggested_correction", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "verdict IN ('confirm', 'dispute_ocr', 'dispute_formula_changed', 'wrong_product')",
            name="ck_product_verifications_verdict",
        ),
    )
    op.create_index("ix_pv_product_id", "product_verifications", ["product_id"])

    op.create_table(
        "analysis_jobs",
        sa.Column("id", sa.String(length=25), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(length=25),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("image_id", sa.String(length=25), nullable=False),
        sa.Column("barcode", sa.String(length=32), nullable=True),
        sa.Column(
            "result_product_id",
            sa.String(length=25),
            sa.ForeignKey("products.id"),
            nullable=True,
        ),
        sa.Column(
            "candidate_products",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("ocr_provider", sa.String(length=32), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'needs_confirmation', 'completed', 'failed')",
            name="ck_analysis_jobs_status",
        ),
    )
    op.create_index(
        "ix_analysis_jobs_user_created",
        "analysis_jobs",
        ["user_id", sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_analysis_jobs_user_created", table_name="analysis_jobs")
    op.drop_table("analysis_jobs")

    op.drop_index("ix_pv_product_id", table_name="product_verifications")
    op.drop_table("product_verifications")

    op.drop_index("ix_posts_type_created_id", table_name="posts")
    op.drop_constraint("ck_posts_post_type", "posts", type_="check")
    op.drop_constraint("fk_posts_alternative_product_id", "posts", type_="foreignkey")
    op.drop_column("posts", "alternative_product_id")
    op.drop_column("posts", "post_type")
