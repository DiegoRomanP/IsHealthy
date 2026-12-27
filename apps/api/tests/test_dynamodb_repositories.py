from __future__ import annotations

from datetime import datetime, timezone

import pytest

from isfitness.application.errors import AlreadyExistsError
from isfitness.domain.entities.analysis_job import AnalysisJob
from isfitness.domain.entities.comment import Comment
from isfitness.domain.entities.like import Like
from isfitness.domain.entities.post import Post
from isfitness.domain.entities.product import Product
from isfitness.domain.entities.user import User
from isfitness.domain.entities.verification import ProductVerification
from isfitness.infrastructure.persistence.dynamodb import (
    DynamoAnalysisCache,
    DynamoAnalysisJobRepository,
    DynamoCommentRepository,
    DynamoIdempotencyStore,
    DynamoLikeRepository,
    DynamoPostRepository,
    DynamoProductRepository,
    DynamoProductVerificationRepository,
    DynamoRateLimitStore,
    DynamoUserRepository,
    InMemoryDynamoTable,
)
from isfitness.infrastructure.persistence.static_ingredient_repository import (
    StaticIngredientRepository,
)


def _now() -> datetime:
    return datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


@pytest.mark.asyncio
async def test_static_ingredients_loaded_without_db() -> None:
    repo = StaticIngredientRepository()
    items = await repo.list_all()
    assert len(items) >= 120
    assert any(i.name == "grasa trans" for i in items)


@pytest.mark.asyncio
async def test_user_uniqueness_and_lookup() -> None:
    table = InMemoryDynamoTable()
    repo = DynamoUserRepository(table)
    user = User(
        id="u1",
        email="Alice@Example.com",
        username="Alice",
        password_hash="hash",
        created_at=_now(),
    )
    await repo.add(user)
    assert (await repo.get_by_email("alice@example.com")) is not None
    assert (await repo.get_by_username("alice")) is not None
    with pytest.raises(AlreadyExistsError):
        await repo.add(
            User(
                id="u2",
                email="alice@example.com",
                username="other",
                password_hash="hash",
                created_at=_now(),
            )
        )


@pytest.mark.asyncio
async def test_feed_denormalized_likes_and_comments() -> None:
    table = InMemoryDynamoTable()
    posts = DynamoPostRepository(table)
    likes = DynamoLikeRepository(table)
    comments = DynamoCommentRepository(table)

    p1 = Post(
        id="p1",
        user_id="u1",
        content="Alerta de prueba",
        image_id=None,
        product_id=None,
        created_at=_now(),
        post_type="warning",
    )
    await posts.add(p1)
    await likes.add(Like(user_id="u2", post_id="p1", created_at=_now()))
    await likes.add(Like(user_id="u2", post_id="p1", created_at=_now()))
    await comments.add(
        Comment(id="c1", post_id="p1", user_id="u2", content="Buen dato", created_at=_now())
    )

    feed = await posts.list_feed(None, 10, post_type="warning")
    assert len(feed) == 1
    assert feed[0].likes_count == 1
    assert feed[0].comments_count == 1
    assert (await likes.liked_post_ids("u2", ["p1"])) == {"p1"}

    await likes.remove("u2", "p1")
    after = await posts.get("p1")
    assert after is not None and after.likes_count == 0


@pytest.mark.asyncio
async def test_product_token_search_and_alternatives() -> None:
    table = InMemoryDynamoTable()
    repo = DynamoProductRepository(table)
    p_low = Product(
        id="pr1",
        name="Cereal Integral Fitness",
        brand="MarcaX",
        fingerprint="fp1",
        created_at=_now(),
        score=35,
        classification="poor",
        barcode="7701234567890",
        category="cereales",
    )
    p_high = Product(
        id="pr2",
        name="Avena Natural Integral",
        brand="MarcaY",
        fingerprint="fp2",
        created_at=_now(),
        score=88,
        classification="good",
        category="cereales",
    )
    await repo.add(p_low)
    await repo.add(p_high)

    assert (await repo.get_by_barcode("7701234567890")) is not None
    found = await repo.search("integral", None, 10)
    assert {p.id for p in found} == {"pr1", "pr2"}
    alts = await repo.list_alternatives("cereales", 60, "pr1", 5)
    assert [p.id for p in alts] == ["pr2"]


@pytest.mark.asyncio
async def test_verifications_jobs_and_ttl_stores() -> None:
    now_ts = [1000.0]
    table = InMemoryDynamoTable(clock=lambda: now_ts[0])
    verif = DynamoProductVerificationRepository(table)
    jobs = DynamoAnalysisJobRepository(table)
    cache = DynamoAnalysisCache(table, clock=lambda: now_ts[0])
    rl = DynamoRateLimitStore(table, clock=lambda: now_ts[0])
    idem = DynamoIdempotencyStore(table, clock=lambda: now_ts[0])

    await verif.upsert(
        ProductVerification(
            user_id="u1",
            product_id="pr1",
            verdict="confirm",
            notes=None,
            suggested_correction=None,
            created_at=_now(),
        )
    )
    summary = await verif.get_summary("pr1", user_id="u1")
    assert summary.confirms_count == 1
    assert summary.user_verdict == "confirm"

    await jobs.add(
        AnalysisJob(
            id="j1",
            user_id="u1",
            status="queued",
            image_id="img1",
            barcode=None,
            result_product_id=None,
            candidate_products=(),
            ocr_provider=None,
            latency_ms=None,
            error_code=None,
            created_at=_now(),
            updated_at=_now(),
        )
    )
    assert (await jobs.get("j1")) is not None

    await cache.set_fingerprint("h1", "fp1", ttl_seconds=10)
    assert (await cache.get_fingerprint("h1")) == "fp1"
    assert (await rl.increment("post:u1:1", ttl_seconds=10)) == 1
    assert (await rl.increment("post:u1:1", ttl_seconds=10)) == 2
    assert await idem.save("post:u1", "k1", b'{"ok":true}', ttl_seconds=10) is True
    assert await idem.save("post:u1", "k1", b'{"ok":false}', ttl_seconds=10) is False
    now_ts[0] = 2000.0
    assert (await cache.get_fingerprint("h1")) is None
    assert (await idem.get("post:u1", "k1")) is None
