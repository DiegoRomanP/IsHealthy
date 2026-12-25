"""Puertos de persistencia que el dominio define.

Los casos de uso solo conocen estas interfaces; `infrastructure/persistence/`
las implementa con SQLAlchemy 2. La paginación es keyset: el cursor es una
tupla (created_at, id) y las listas se ordenan (created_at DESC, id DESC).
"""
from __future__ import annotations

from datetime import datetime
from typing import Protocol

from isfitness.domain.entities.analysis_job import AnalysisJob, VisualCandidate
from isfitness.domain.entities.comment import Comment
from isfitness.domain.entities.ingredient import Ingredient
from isfitness.domain.entities.like import Like
from isfitness.domain.entities.post import Post
from isfitness.domain.entities.product import Product
from isfitness.domain.entities.user import User, UserRef
from isfitness.domain.entities.verification import (
    ProductVerification,
    VerificationSummary,
)

CursorKey = tuple[datetime, str]


class UserRepository(Protocol):
    async def get_by_id(self, user_id: str) -> User | None: ...

    async def get_ref_by_id(self, user_id: str) -> UserRef | None: ...

    async def get_by_ids(self, user_ids: list[str]) -> dict[str, User]: ...

    async def get_by_email(self, email: str) -> User | None: ...

    async def get_by_username(self, username: str) -> User | None: ...

    async def add(self, user: User) -> User: ...


class PostRepository(Protocol):
    async def get(self, post_id: str) -> Post | None: ...

    async def add(self, post: Post) -> Post: ...

    async def delete(self, post: Post) -> None: ...

    async def list_feed(
        self, cursor: CursorKey | None, limit: int, post_type: str | None = None
    ) -> list[Post]:
        """Devuelve hasta `limit` posts en (created_at DESC, id DESC),
        estrictamente anteriores a `cursor` (exclusivo) si se provee."""
        ...


class CommentRepository(Protocol):
    async def add(self, comment: Comment) -> Comment: ...

    async def list_by_post(self, post_id: str, cursor: CursorKey | None, limit: int) -> list[Comment]: ...

    async def count_by_posts(self, post_ids: list[str]) -> dict[str, int]: ...


class LikeRepository(Protocol):
    async def add(self, like: Like) -> None: ...

    async def remove(self, user_id: str, post_id: str) -> None: ...

    async def count_by_post(self, post_id: str) -> int: ...

    async def count_by_posts(self, post_ids: list[str]) -> dict[str, int]: ...

    async def liked_post_ids(self, user_id: str, post_ids: list[str]) -> set[str]: ...


class ProductRepository(Protocol):
    async def get(self, product_id: str) -> Product | None: ...

    async def get_by_ids(self, product_ids: list[str]) -> dict[str, Product]: ...

    async def get_by_fingerprint(self, fingerprint: str) -> Product | None: ...

    async def add(self, product: Product) -> Product: ...

    async def search(
        self, query: str | None, cursor: CursorKey | None, limit: int
    ) -> list[Product]:
        """Búsqueda por nombre/marca (substring case-insensitive); vacío =
        lista reciente. Keyset (created_at DESC, id DESC), cursor exclusivo."""
        ...

    async def bump_analysis_count(self, product_id: str) -> None: ...

    async def get_by_barcode(self, barcode: str) -> Product | None: ...

    async def list_alternatives(
        self, category: str, min_score: int, exclude_product_id: str, limit: int
    ) -> list[Product]: ...

    async def update_verification_status(
        self, product_id: str, status: str
    ) -> None: ...


class IngredientRepository(Protocol):
    """Tabla de ingredientes versionada (.docs/backend/scoring.md §5) — lectura."""

    async def list_all(self) -> list[Ingredient]: ...


class ProductVerificationRepository(Protocol):
    async def upsert(
        self, verification: ProductVerification
    ) -> ProductVerification: ...

    async def get_summary(
        self, product_id: str, user_id: str | None = None
    ) -> VerificationSummary: ...


class AnalysisJobRepository(Protocol):
    async def add(self, job: AnalysisJob) -> AnalysisJob: ...

    async def get(self, job_id: str) -> AnalysisJob | None: ...

    async def update_status(
        self,
        job_id: str,
        status: str,
        updated_at: datetime,
        *,
        result_product_id: str | None = None,
        candidate_products: tuple[VisualCandidate, ...] | None = None,
        ocr_provider: str | None = None,
        latency_ms: int | None = None,
        error_code: str | None = None,
    ) -> AnalysisJob | None: ...
