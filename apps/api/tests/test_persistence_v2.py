from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from isfitness.domain.entities.analysis_job import AnalysisJob, VisualCandidate
from isfitness.domain.entities.product import Product
from isfitness.domain.entities.verification import ProductVerification
from isfitness.domain.ports.job_queue import AnalysisJobPayload
from isfitness.domain.ports.visual_index import VisualEmbeddingRecord
from isfitness.infrastructure.cache.feed_cache import RedisFeedCache, build_feed_cache_key
from isfitness.infrastructure.persistence.job_repository import (
    SqlAlchemyAnalysisJobRepository,
)
from isfitness.infrastructure.persistence.models import (
    AnalysisJobORM,
    PostORM,
    ProductORM,
    ProductVerificationORM,
    ProductVisualEmbeddingORM,
)
from isfitness.infrastructure.persistence.repositories import (
    SqlAlchemyPostRepository,
    SqlAlchemyProductRepository,
)
from isfitness.infrastructure.persistence.verification_repository import (
    SqlAlchemyProductVerificationRepository,
)
from isfitness.infrastructure.persistence.visual_repository import (
    SqlAlchemyVisualIndexRepository,
)
from isfitness.infrastructure.queue.redis_job_queue import (
    ANALYSIS_JOBS_STREAM,
    RedisAnalysisJobQueue,
)

NOW = datetime(2026, 12, 25, 3, 0, 0, tzinfo=timezone.utc)


class _FakeResult:
    def __init__(self, rows=None, scalar=None, first=None) -> None:
        self._rows = rows or []
        self._scalar = scalar
        self._first = first

    def all(self):
        return list(self._rows)

    def first(self):
        return self._first if self._first is not None else (self._rows[0] if self._rows else None)

    def scalar_one_or_none(self):
        return self._scalar

    def scalar(self):
        return self._scalar


class _FakeRow:
    def __init__(self, **kwargs) -> None:
        for k, v in kwargs.items():
            setattr(self, k, v)


class _RecordingSession:
    def __init__(self, results=None, get_map=None) -> None:
        self.executed: list[tuple[object, dict | None]] = []
        self.added: list[object] = []
        self.flushed = 0
        self._results = list(results or [])
        self._get_map = dict(get_map or {})

    async def execute(self, stmt, params=None):
        self.executed.append((stmt, params))
        if self._results:
            return self._results.pop(0)
        return _FakeResult()

    async def scalars(self, stmt):
        self.executed.append((stmt, None))
        if self._results:
            return _FakeResult(rows=self._results.pop(0))
        return _FakeResult(rows=[])

    async def scalar(self, stmt):
        self.executed.append((stmt, None))
        if self._results:
            return self._results.pop(0)
        return None

    async def get(self, model, pk):
        return self._get_map.get((model, pk))

    def add(self, obj) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        self.flushed += 1

    def begin_nested(self):
        return _NoopCtx()


class _NoopCtx:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeRedis:
    def __init__(self, messages=None) -> None:
        self.store: dict[str, bytes] = {}
        self.streams: list[tuple[str, dict[str, str]]] = []
        self.published: list[tuple[str, bytes]] = []
        self._messages = list(messages or [])

    async def get(self, key: str):
        return self.store.get(key)

    async def set(self, key: str, value: bytes, ex: int | None = None):
        self.store[key] = value

    async def incr(self, key: str):
        current = int(self.store.get(key) or 0) + 1
        self.store[key] = str(current).encode("utf-8")
        return current

    async def xadd(self, stream: str, fields: dict[str, str]):
        self.streams.append((stream, fields))
        return b"1-0"

    async def publish(self, channel: str, message: bytes):
        self.published.append((channel, message))
        return 1

    def pubsub(self):
        return _FakePubSub(self._messages)


class _FakePubSub:
    def __init__(self, messages: list[dict]) -> None:
        self._messages = list(messages)
        self.subscribed: list[str] = []
        self.unsubscribed: list[str] = []
        self.closed = False

    async def subscribe(self, channel: str) -> None:
        self.subscribed.append(channel)

    async def get_message(self, ignore_subscribe_messages: bool = True, timeout: float = 1.0):
        if self._messages:
            return self._messages.pop(0)
        return None

    async def unsubscribe(self, channel: str) -> None:
        self.unsubscribed.append(channel)

    async def aclose(self) -> None:
        self.closed = True


def test_orm_models_match_v2_migrations():
    product_cols = set(ProductORM.__table__.columns.keys())
    assert {
        "barcode",
        "category",
        "nova_group",
        "front_claims",
        "claim_alerts",
        "verification_status",
        "ocr_confidence",
        "recognition_source",
        "image_id",
    }.issubset(product_cols)

    post_cols = set(PostORM.__table__.columns.keys())
    assert {"post_type", "alternative_product_id"}.issubset(post_cols)

    assert ProductVisualEmbeddingORM.__tablename__ == "product_visual_embeddings"
    assert "embedding" not in ProductVisualEmbeddingORM.__table__.columns

    assert ProductVerificationORM.__tablename__ == "product_verifications"
    assert AnalysisJobORM.__tablename__ == "analysis_jobs"


def test_feed_cache_key_includes_post_type():
    key_all = build_feed_cache_key(2, "u1", None, 20, None)
    key_warn = build_feed_cache_key(2, "u1", None, 20, "warning")
    assert key_all == "feed:v2:viewer=u1:type=all:cursor=:limit=20"
    assert key_warn == "feed:v2:viewer=u1:type=warning:cursor=:limit=20"
    assert key_all != key_warn


async def test_redis_feed_cache_get_set_page_isolates_post_type():
    redis = _FakeRedis()
    cache = RedisFeedCache("redis://unused", client=redis)
    await cache.set_page(1, "u1", None, 20, b'{"posts":[]}', 30, post_type="warning")
    assert await cache.get_page(1, "u1", None, 20, post_type="warning") == b'{"posts":[]}'
    assert await cache.get_page(1, "u1", None, 20, post_type="review") is None
    assert await cache.get_page(1, "u1", None, 20) is None


async def test_visual_repository_add_phash_and_search_similar():
    session = _RecordingSession(
        results=[
            _FakeResult(),
            _FakeResult(rows=[_FakeRow(product_id="p1", image_id="img1", dist=4)]),
            _FakeResult(),
            _FakeResult(rows=[_FakeRow(product_id="p1", image_id="img1", similarity=0.92)]),
        ]
    )
    repo = SqlAlchemyVisualIndexRepository(session)
    await repo.add_embedding(
        VisualEmbeddingRecord(
            id="ve1",
            product_id="p1",
            image_id="img1",
            phash=(1 << 63) + 5,
            embedding=(0.1, 0.2, 0.3),
            model_version="v1",
            created_at=NOW,
            view_type="front",
        )
    )
    insert_stmt, insert_params = session.executed[0]
    assert "CAST(:embedding AS vector)" in str(insert_stmt)
    assert insert_params["embedding"] == "[0.1,0.2,0.3]"
    assert insert_params["phash"] == -(1 << 63) + 5

    phash_matches = await repo.find_by_phash(10, max_hamming_distance=4)
    assert len(phash_matches) == 1
    assert phash_matches[0].product_id == "p1"
    assert phash_matches[0].similarity == pytest.approx(1.0 - 4 / 64.0)
    phash_stmt, phash_params = session.executed[1]
    assert "DISTINCT ON (product_id)" in str(phash_stmt)
    assert "bit_count" in str(phash_stmt)
    assert phash_params["max_hamming"] == 4

    vec_matches = await repo.search_similar((0.1, 0.2, 0.3), "v1", limit=5, min_similarity=0.8)
    assert len(vec_matches) == 1
    assert vec_matches[0].similarity == pytest.approx(0.92)
    assert "SET LOCAL hnsw.ef_search = 40" in str(session.executed[2][0])
    search_stmt, search_params = session.executed[3]
    assert "CAST(:embedding AS vector)" in str(search_stmt)
    assert search_params["model_version"] == "v1"
    assert search_params["min_similarity"] == 0.8
    assert search_params["limit"] == 5


async def test_verification_repository_upsert_and_summary():
    session = _RecordingSession(
        results=[
            _FakeResult(),
            _FakeResult(first=(3, 2)),
            "dispute_ocr",
        ]
    )
    repo = SqlAlchemyProductVerificationRepository(session)
    v = ProductVerification(
        user_id="u1",
        product_id="p1",
        verdict="dispute_ocr",
        notes="bad read",
        suggested_correction={"name": "Bar"},
        created_at=NOW,
    )
    saved = await repo.upsert(v)
    assert saved == v
    assert "ON CONFLICT" in str(session.executed[0][0])

    summary = await repo.get_summary("p1", user_id="u1")
    assert summary.confirms_count == 3
    assert summary.disputes_count == 2
    assert summary.user_verdict == "dispute_ocr"
    assert summary.status == "disputed"


async def test_job_repository_add_get_and_update_status():
    candidate = VisualCandidate(
        product_id="p1",
        name="Barrita",
        brand="Brand",
        score=70,
        classification="saludable",
        similarity=0.91,
        image_id="img1",
    )
    job_orm = AnalysisJobORM(
        id="j1",
        user_id="u1",
        status="completed",
        image_id="img1",
        barcode="7791234567890",
        result_product_id="p1",
        candidate_products=[
            {
                "product_id": "p1",
                "name": "Barrita",
                "brand": "Brand",
                "score": 70,
                "classification": "saludable",
                "similarity": 0.91,
                "image_id": "img1",
            }
        ],
        ocr_provider="rapidocr",
        latency_ms=1200,
        error_code=None,
        created_at=NOW,
        updated_at=NOW,
    )
    session = _RecordingSession(
        results=[_FakeResult(scalar=job_orm)],
        get_map={(AnalysisJobORM, "j1"): job_orm},
    )
    repo = SqlAlchemyAnalysisJobRepository(session)
    job = AnalysisJob(
        id="j1",
        user_id="u1",
        status="queued",
        image_id="img1",
        barcode="7791234567890",
        result_product_id=None,
        candidate_products=(),
        ocr_provider=None,
        latency_ms=None,
        error_code=None,
        created_at=NOW,
        updated_at=NOW,
    )
    await repo.add(job)
    assert session.flushed == 1
    assert isinstance(session.added[0], AnalysisJobORM)

    loaded = await repo.get("j1")
    assert loaded is not None
    assert loaded.candidate_products == (candidate,)

    updated = await repo.update_status(
        "j1",
        "completed",
        NOW,
        result_product_id="p1",
        candidate_products=(candidate,),
        ocr_provider="rapidocr",
        latency_ms=1200,
    )
    assert updated is not None
    assert updated.status == "completed"


async def test_product_and_post_repositories_v2_queries():
    product_orm = ProductORM(
        id="p1",
        name="Barrita",
        brand="Brand",
        fingerprint="fp1",
        created_at=NOW,
        score=80,
        classification="saludable",
        nutrition=None,
        ingredients=[],
        warnings=[],
        analysis_count=2,
        barcode="7790001",
        category="barritas",
        nova_group=2,
        front_claims=["integral"],
        claim_alerts=[
            {
                "code": "C1",
                "severity": "high",
                "claim_detected": "integral",
                "evidence": ["harina"],
                "explanation": "refinada",
            }
        ],
        verification_status="community_verified",
        ocr_confidence=Decimal("0.912"),
        recognition_source="ocr_fast",
        image_id="img1",
    )
    post_orm = PostORM(
        id="post1",
        user_id="u1",
        content="alert",
        image_id=None,
        product_id="p1",
        created_at=NOW,
        post_type="warning",
        alternative_product_id="p2",
    )
    session = _RecordingSession(
        results=[
            product_orm,
            [product_orm],
            _FakeResult(),
            [post_orm],
        ]
    )
    product_repo = SqlAlchemyProductRepository(session)
    by_barcode = await product_repo.get_by_barcode("7790001")
    assert by_barcode is not None
    assert by_barcode.barcode == "7790001"
    assert by_barcode.nova_group == 2
    assert by_barcode.ocr_confidence == pytest.approx(0.912)
    assert len(by_barcode.claim_alerts) == 1

    alts = await product_repo.list_alternatives("barritas", 50, "p0", 5)
    assert len(alts) == 1
    assert "products.score DESC" in str(session.executed[1][0]).replace('"', "")

    await product_repo.update_verification_status("p1", "disputed")
    assert "UPDATE products" in str(session.executed[2][0])

    post_repo = SqlAlchemyPostRepository(session)
    posts = await post_repo.list_feed(None, 10, post_type="warning")
    assert len(posts) == 1
    assert posts[0].post_type == "warning"
    assert posts[0].alternative_product_id == "p2"
    assert "post_type" in str(session.executed[3][0])


async def test_redis_job_queue_enqueue_publish_and_subscribe():
    event = json.dumps({"status": "completed"}).encode("utf-8")
    redis = _FakeRedis(messages=[{"type": "message", "data": event}])
    queue = RedisAnalysisJobQueue("redis://unused", client=redis, timeout_seconds=0.05)
    await queue.enqueue(
        AnalysisJobPayload(
            job_id="j1",
            user_id="u1",
            image_id="img1",
            content_type="image/webp",
            barcode="779123",
            force_ocr=True,
        )
    )
    assert len(redis.streams) == 1
    stream, fields = redis.streams[0]
    assert stream == ANALYSIS_JOBS_STREAM
    assert fields["job_id"] == "j1"
    assert fields["force_ocr"] == "1"

    await queue.publish_event("j1", event)
    assert redis.published == [("analysis:job:j1", event)]

    received = [chunk async for chunk in queue.subscribe_events("j1")]
    assert received == [event]
