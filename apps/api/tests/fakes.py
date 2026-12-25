"""Adaptadores FAKE in-memory para tests de casos de uso (sin red)."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

from isfitness.application.dtos import FeedPage
from isfitness.application.errors import AlreadyExistsError
from isfitness.domain.ids import new_id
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
from isfitness.domain.ports.cache import FeedCache
from isfitness.domain.ports.storage import StoredImage
from isfitness.domain.ports.visual_index import VisualEmbeddingRecord, VisualMatch


class FakeClock:
    """UTC determinista; avanza 1 s por llamada para ordenar entidades."""

    def __init__(self, start: datetime | None = None) -> None:
        self._current = start or datetime(2026, 12, 17, 2, 0, 0, tzinfo=timezone.utc)
        self._step = timedelta(seconds=1)

    def now(self) -> datetime:
        self._current += self._step
        return self._current


class FakeHasher:
    async def hash(self, password: str) -> str:
        return f"hashed:{password}"

    async def verify(self, password: str, hashed: str) -> bool:
        return hashed == f"hashed:{password}"


class FakeTokenService:
    def create_access_token(self, user_id: str) -> str:
        return f"token:{user_id}"

    def decode_user_id(self, token: str) -> str | None:
        return token.removeprefix("token:") if token.startswith("token:") else None


class FakeUserRepository:
    def __init__(self) -> None:
        self._by_id: dict[str, User] = {}

    async def get_by_id(self, user_id: str) -> User | None:
        return self._by_id.get(user_id)

    async def get_ref_by_id(self, user_id: str) -> UserRef | None:
        user = self._by_id.get(user_id)
        return UserRef(id=user.id, username=user.username) if user else None

    async def get_by_ids(self, user_ids: list[str]) -> dict[str, User]:
        return {uid: u for uid, u in self._by_id.items() if uid in user_ids}

    async def get_by_email(self, email: str) -> User | None:
        matches = [u for u in self._by_id.values() if u.email == email]
        return matches[0] if matches else None

    async def get_by_username(self, username: str) -> User | None:
        matches = [u for u in self._by_id.values() if u.username == username]
        return matches[0] if matches else None

    async def add(self, user: User) -> User:
        if any(u.email == user.email for u in self._by_id.values()):
            raise AssertionError("unique email violado")
        if any(u.username == user.username for u in self._by_id.values()):
            raise AssertionError("unique username violado")
        self._by_id[user.id] = user
        return user


class FakePostRepository:
    def __init__(self) -> None:
        self._by_id: dict[str, Post] = {}

    async def get(self, post_id: str) -> Post | None:
        return self._by_id.get(post_id)

    async def add(self, post: Post) -> Post:
        self._by_id[post.id] = post
        return post

    async def delete(self, post: Post) -> None:
        self._by_id.pop(post.id, None)

    async def list_feed(
        self, cursor, limit: int, post_type: str | None = None
    ) -> list[Post]:
        posts = sorted(
            self._by_id.values(),
            key=lambda p: (p.created_at, p.id),
            reverse=True,
        )
        if post_type is not None:
            posts = [p for p in posts if p.post_type == post_type]
        if cursor is not None:
            created_at, entity_id = cursor
            posts = [p for p in posts if (p.created_at, p.id) < (created_at, entity_id)]
        return posts[:limit]


class FakeCommentRepository:
    def __init__(self) -> None:
        self._comments: list[Comment] = []

    async def add(self, comment: Comment) -> Comment:
        self._comments.append(comment)
        return comment

    async def list_by_post(self, post_id: str, cursor, limit: int) -> list[Comment]:
        rows = sorted(
            [c for c in self._comments if c.post_id == post_id],
            key=lambda c: (c.created_at, c.id),
            reverse=True,
        )
        if cursor is not None:
            created_at, entity_id = cursor
            rows = [c for c in rows if (c.created_at, c.id) < (created_at, entity_id)]
        return rows[:limit]

    async def count_by_posts(self, post_ids: list[str]) -> dict[str, int]:
        counts = {pid: 0 for pid in post_ids}
        for comment in self._comments:
            if comment.post_id in counts:
                counts[comment.post_id] += 1
        return counts


class FakeLikeRepository:
    def __init__(self) -> None:
        self._likes: list[Like] = []

    async def add(self, like: Like) -> None:
        if any(
            l.user_id == like.user_id and l.post_id == like.post_id for l in self._likes
        ):
            return  # idempotente (unique user+post)
        self._likes.append(like)

    async def remove(self, user_id: str, post_id: str) -> None:
        self._likes = [
            l for l in self._likes if not (l.user_id == user_id and l.post_id == post_id)
        ]

    async def count_by_post(self, post_id: str) -> int:
        return sum(1 for l in self._likes if l.post_id == post_id)

    async def count_by_posts(self, post_ids: list[str]) -> dict[str, int]:
        return {
            pid: sum(1 for l in self._likes if l.post_id == pid) for pid in post_ids
        }

    async def liked_post_ids(self, user_id: str, post_ids: list[str]) -> set[str]:
        return {
            l.post_id
            for l in self._likes
            if l.user_id == user_id and l.post_id in post_ids
        }


class FakeProductRepository:
    def __init__(self, products: list[Product] | None = None) -> None:
        self._by_id = {p.id: p for p in (products or [])}
        self.get_by_fingerprint_calls = 0
        self.add_calls = 0
        self.bump_calls = 0

    async def get(self, product_id: str) -> Product | None:
        return self._by_id.get(product_id)

    async def get_by_ids(self, product_ids: list[str]) -> dict[str, Product]:
        return {pid: p for pid, p in self._by_id.items() if pid in product_ids}

    async def get_by_fingerprint(self, fingerprint: str) -> Product | None:
        self.get_by_fingerprint_calls += 1
        for product in self._by_id.values():
            if product.fingerprint == fingerprint:
                return product
        return None

    async def add(self, product: Product) -> Product:
        self.add_calls += 1
        if product.fingerprint and any(
            p.fingerprint == product.fingerprint for p in self._by_id.values()
        ):
            raise AlreadyExistsError("El producto ya fue analizado")
        self._by_id[product.id] = product
        return product

    async def search(self, query, cursor, limit: int) -> list[Product]:
        rows = sorted(
            self._by_id.values(),
            key=lambda p: (p.created_at, p.id),
            reverse=True,  # (created_at DESC, id DESC)
        )
        if query:
            needle = query.strip().lower()
            rows = [
                p
                for p in rows
                if needle in p.name.lower()
                or (p.brand is not None and needle in p.brand.lower())
            ]
        if cursor is not None:
            created_at, entity_id = cursor
            rows = [p for p in rows if (p.created_at, p.id) < (created_at, entity_id)]
        return rows[:limit]

    async def bump_analysis_count(self, product_id: str) -> None:
        self.bump_calls += 1
        product = self._by_id.get(product_id)
        if product is not None:
            self._by_id[product_id] = replace(
                product, analysis_count=product.analysis_count + 1
            )

    async def get_by_barcode(self, barcode: str) -> Product | None:
        for product in self._by_id.values():
            if product.barcode == barcode:
                return product
        return None

    async def list_alternatives(
        self, category: str, min_score: int, exclude_product_id: str, limit: int
    ) -> list[Product]:
        candidates = [
            p
            for p in self._by_id.values()
            if p.id != exclude_product_id
            and p.category == category
            and p.score is not None
            and p.score >= min_score
        ]
        candidates.sort(key=lambda p: (p.score or 0, p.created_at, p.id), reverse=True)
        return candidates[:limit]

    async def update_verification_status(
        self, product_id: str, status: str
    ) -> None:
        product = self._by_id.get(product_id)
        if product is not None:
            self._by_id[product_id] = replace(product, verification_status=status)


class FakeProductVerificationRepository:
    def __init__(self) -> None:
        self._by_key: dict[tuple[str, str], ProductVerification] = {}

    async def upsert(
        self, verification: ProductVerification
    ) -> ProductVerification:
        self._by_key[(verification.user_id, verification.product_id)] = verification
        return verification

    async def get_summary(
        self, product_id: str, user_id: str | None = None
    ) -> VerificationSummary:
        rows = [v for v in self._by_key.values() if v.product_id == product_id]
        confirms = sum(1 for v in rows if v.verdict == "confirm")
        disputes = len(rows) - confirms
        user_verdict = (
            self._by_key[(user_id, product_id)].verdict
            if user_id is not None and (user_id, product_id) in self._by_key
            else None
        )
        if disputes >= 2 and disputes > confirms:
            status = "disputed"
        elif confirms >= 2 and confirms > disputes:
            status = "community_verified"
        else:
            status = "unverified"
        return VerificationSummary(
            status=status,
            confirms_count=confirms,
            disputes_count=disputes,
            user_verdict=user_verdict,
        )


class FakeAnalysisJobRepository:
    def __init__(self) -> None:
        self._by_id: dict[str, AnalysisJob] = {}

    async def add(self, job: AnalysisJob) -> AnalysisJob:
        self._by_id[job.id] = job
        return job

    async def get(self, job_id: str) -> AnalysisJob | None:
        return self._by_id.get(job_id)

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
    ) -> AnalysisJob | None:
        job = self._by_id.get(job_id)
        if job is None:
            return None
        updated = replace(
            job,
            status=status,
            updated_at=updated_at,
            result_product_id=(
                result_product_id
                if result_product_id is not None
                else job.result_product_id
            ),
            candidate_products=(
                candidate_products
                if candidate_products is not None
                else job.candidate_products
            ),
            ocr_provider=ocr_provider if ocr_provider is not None else job.ocr_provider,
            latency_ms=latency_ms if latency_ms is not None else job.latency_ms,
            error_code=error_code if error_code is not None else job.error_code,
        )
        self._by_id[job_id] = updated
        return updated


class FakeVisualIndexRepository:
    def __init__(self) -> None:
        self._records: list[VisualEmbeddingRecord] = []

    async def add_embedding(self, record: VisualEmbeddingRecord) -> None:
        self._records.append(record)

    async def find_by_phash(
        self, phash: int, max_hamming_distance: int = 4
    ) -> list[VisualMatch]:
        matches: list[VisualMatch] = []
        for record in self._records:
            distance = (record.phash ^ phash).bit_count()
            if distance <= max_hamming_distance:
                similarity = 1.0 - (distance / 64.0)
                matches.append(
                    VisualMatch(
                        product_id=record.product_id,
                        similarity=similarity,
                        image_id=record.image_id,
                    )
                )
        matches.sort(key=lambda m: m.similarity, reverse=True)
        return matches

    async def search_similar(
        self,
        embedding: tuple[float, ...],
        model_version: str,
        limit: int = 5,
        min_similarity: float = 0.0,
    ) -> list[VisualMatch]:
        matches: list[VisualMatch] = []
        norm_q = sum(x * x for x in embedding) ** 0.5
        if norm_q == 0.0:
            return []
        for record in self._records:
            if record.model_version != model_version:
                continue
            norm_r = sum(x * x for x in record.embedding) ** 0.5
            if norm_r == 0.0 or len(record.embedding) != len(embedding):
                continue
            dot = sum(a * b for a, b in zip(embedding, record.embedding))
            sim = dot / (norm_q * norm_r)
            if sim >= min_similarity:
                matches.append(
                    VisualMatch(
                        product_id=record.product_id,
                        similarity=sim,
                        image_id=record.image_id,
                    )
                )
        matches.sort(key=lambda m: m.similarity, reverse=True)
        return matches[:limit]


class FakeIngredientRepository:
    def __init__(self, rows: list[Ingredient]) -> None:
        self._rows = rows

    async def list_all(self) -> list[Ingredient]:
        return list(self._rows)


class FakeAnalysisCache:
    """Cache de análisis in-memory; cuenta operaciones para aserciones."""

    def __init__(self) -> None:
        self._fingerprints: dict[str, str] = {}
        self._analyses: dict[str, bytes] = {}
        self.set_fingerprint_calls = 0
        self.set_analysis_calls = 0
        self.get_analysis_calls = 0

    async def get_fingerprint(self, image_hash: str) -> str | None:
        return self._fingerprints.get(image_hash)

    async def set_fingerprint(
        self, image_hash: str, fingerprint: str, ttl_seconds: int
    ) -> None:
        self.set_fingerprint_calls += 1
        self._fingerprints[image_hash] = fingerprint

    async def get_analysis(self, fingerprint: str) -> bytes | None:
        self.get_analysis_calls += 1
        return self._analyses.get(fingerprint)

    async def set_analysis(
        self, fingerprint: str, payload: bytes, ttl_seconds: int
    ) -> None:
        self.set_analysis_calls += 1
        self._analyses[fingerprint] = payload


class FakeImageStorage:
    """Guarda nada; devuelve claves deterministas y cuenta llamadas."""

    def __init__(self) -> None:
        self.calls = 0

    async def save_image(self, data: bytes, content_type: str) -> str | None:
        self.calls += 1
        return f"analysis/test-{self.calls}"


class FakePostImageStorage:
    """PostImageStorage in-memory: dict image_id → StoredImage."""

    def __init__(self) -> None:
        self._images: dict[str, StoredImage] = {}

    async def save_post_image(self, data: bytes, content_type: str) -> str:
        image_id = new_id()
        self._images[image_id] = StoredImage(data=data, content_type=content_type)
        return image_id

    async def get_post_image(self, image_id: str) -> StoredImage | None:
        return self._images.get(image_id)

    async def exists_post_image(self, image_id: str) -> bool:
        return image_id in self._images


class NoopFeedCache:
    """FeedCache sin red; cuenta invalidaciones para aserciones."""

    def __init__(self) -> None:
        self.invalidations = 0
        self.pages: dict[str, FeedPage] = {}

    async def version(self) -> int:
        return self.invalidations

    async def get(self, key: str) -> bytes | None:
        page = self.pages.get(key)
        return page.model_dump_json().encode("utf-8") if page else None

    async def set(self, key: str, payload: bytes, ttl_seconds: int) -> None:
        from isfitness.application.dtos import FeedPage

        self.pages[key] = FeedPage.model_validate_json(payload)

    async def get_page(
        self,
        version: int,
        viewer_id: str,
        cursor: str | None,
        limit: int,
        post_type: str | None = None,
    ) -> bytes | None:
        key = (
            f"feed:v{version}:viewer={viewer_id}"
            f":type={post_type or 'all'}"
            f":cursor={cursor or ''}:limit={limit}"
        )
        return await self.get(key)

    async def set_page(
        self,
        version: int,
        viewer_id: str,
        cursor: str | None,
        limit: int,
        payload: bytes,
        ttl_seconds: int,
        post_type: str | None = None,
    ) -> None:
        key = (
            f"feed:v{version}:viewer={viewer_id}"
            f":type={post_type or 'all'}"
            f":cursor={cursor or ''}:limit={limit}"
        )
        await self.set(key, payload, ttl_seconds)

    async def invalidate(self) -> None:
        self.invalidations += 1
        self.pages.clear()


FakeFeedCache = NoopFeedCache


class FakeAnalysisJobQueue:
    def __init__(self, events: dict[str, list[bytes]] | None = None) -> None:
        self.enqueued: list[object] = []
        self.published: list[tuple[str, bytes]] = []
        self._events = dict(events or {})

    async def enqueue(self, payload: object) -> None:
        self.enqueued.append(payload)

    async def publish_event(self, job_id: str, payload: bytes) -> None:
        self.published.append((job_id, payload))
        self._events.setdefault(job_id, []).append(payload)

    async def subscribe_events(self, job_id: str):
        for event in list(self._events.get(job_id, [])):
            yield event
