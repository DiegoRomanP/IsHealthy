from __future__ import annotations

import sys
import types
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from isfitness.application.errors import AlreadyExistsError, NotFoundError
from isfitness.domain.entities.analysis_job import AnalysisJob
from isfitness.domain.entities.comment import Comment
from isfitness.domain.entities.like import Like
from isfitness.domain.entities.post import Post
from isfitness.domain.entities.product import Product
from isfitness.domain.entities.user import User
from isfitness.domain.entities.verification import ProductVerification
from isfitness.infrastructure.persistence.dynamodb import (
    Boto3DynamoTable,
    DynamoAnalysisCache,
    DynamoAnalysisJobRepository,
    DynamoCommentRepository,
    DynamoIdempotencyStore,
    DynamoLikeRepository,
    DynamoMediaRegistry,
    DynamoPostRepository,
    DynamoProductRepository,
    DynamoProductVerificationRepository,
    DynamoRateLimitStore,
    DynamoUserRepository,
    InMemoryDynamoTable,
)
from isfitness.infrastructure.persistence.dynamodb.repositories import _tokenize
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


def _make_mock_boto_table(
    *,
    fake_table: Any,
    fake_resource: Any,
    fake_client: Any,
    clock: Any,
) -> Boto3DynamoTable:
    instance = object.__new__(Boto3DynamoTable)
    instance._table = fake_table
    instance._resource = fake_resource
    instance._client = fake_client
    instance._table_name = "test-table"
    instance._clock = clock
    return instance


def _install_fake_boto3_key(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeCond:
        def __init__(self, expr: Any) -> None:
            self.expr = expr

        def __and__(self, other: FakeCond) -> FakeCond:
            return FakeCond(("AND", self.expr, other.expr))

    class FakeKey:
        def __init__(self, name: str) -> None:
            self.name = name

        def eq(self, value: Any) -> FakeCond:
            return FakeCond(("eq", self.name, value))

        def begins_with(self, value: Any) -> FakeCond:
            return FakeCond(("begins_with", self.name, value))

        def between(self, low: Any, high: Any) -> FakeCond:
            return FakeCond(("between", self.name, low, high))

        def gt(self, value: Any) -> FakeCond:
            return FakeCond(("gt", self.name, value))

        def lt(self, value: Any) -> FakeCond:
            return FakeCond(("lt", self.name, value))

    boto3_mod = types.ModuleType("boto3")
    dynamodb_mod = types.ModuleType("boto3.dynamodb")
    conditions_mod = types.ModuleType("boto3.dynamodb.conditions")
    conditions_mod.Key = FakeKey
    monkeypatch.setitem(sys.modules, "boto3", boto3_mod)
    monkeypatch.setitem(sys.modules, "boto3.dynamodb", dynamodb_mod)
    monkeypatch.setitem(sys.modules, "boto3.dynamodb.conditions", conditions_mod)


@pytest.mark.asyncio
async def test_boto3_ttl_read_filtering(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_fake_boto3_key(monkeypatch)
    now_ts = [1000.0]

    class FakeTable:
        def get_item(self, Key: dict[str, str]) -> dict[str, Any]:
            if Key["PK"] == "EXPIRED":
                return {"Item": {"PK": "EXPIRED", "SK": "M", "ttl": 900}}
            return {"Item": {"PK": "VALID", "SK": "M", "ttl": 1500}}

        def query(self, **kwargs: Any) -> dict[str, Any]:
            return {
                "Items": [
                    {"PK": "P", "SK": "A", "ttl": 500},
                    {"PK": "P", "SK": "B", "ttl": 1500},
                    {"PK": "P", "SK": "C"},
                ]
            }

    class FakeResource:
        def batch_get_item(self, RequestItems: dict[str, Any]) -> dict[str, Any]:
            return {
                "Responses": {
                    "test-table": [
                        {"PK": "1", "SK": "M", "ttl": 1000},
                        {"PK": "2", "SK": "M", "ttl": 1001},
                    ]
                }
            }

    table = _make_mock_boto_table(
        fake_table=FakeTable(),
        fake_resource=FakeResource(),
        fake_client=None,
        clock=lambda: now_ts[0],
    )
    assert (await table.get_item("EXPIRED", "M")) is None
    assert (await table.get_item("VALID", "M")) is not None
    queried = await table.query("P")
    assert [i["SK"] for i in queried] == ["B", "C"]
    batched = await table.batch_get_item([("1", "M"), ("2", "M")])
    assert [i["PK"] for i in batched] == ["2"]


@pytest.mark.asyncio
async def test_comments_cursor_prefix_pagination_over_80() -> None:
    table = InMemoryDynamoTable()
    posts = DynamoPostRepository(table)
    comments = DynamoCommentRepository(table)
    base = _now()
    await posts.add(
        Post(
            id="p1",
            user_id="u1",
            content="Post largo",
            image_id=None,
            product_id=None,
            created_at=base,
            post_type="discovery",
        )
    )
    total = 85
    for idx in range(total):
        await comments.add(
            Comment(
                id=f"c{idx:03d}",
                post_id="p1",
                user_id="u2",
                content=f"msg {idx}",
                created_at=base + timedelta(seconds=idx),
            )
        )
    collected: list[str] = []
    cursor = None
    while True:
        page = await comments.list_by_post("p1", cursor, limit=20)
        if not page:
            break
        collected.extend(c.id for c in page)
        if len(page) < 20:
            break
        cursor = (page[-1].created_at, page[-1].id)

    assert len(collected) == total
    assert len(set(collected)) == total
    assert collected[0] == "c084"
    assert collected[-1] == "c000"


@pytest.mark.asyncio
async def test_boto3_query_prefix_and_cursor_drops_exact_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_fake_boto3_key(monkeypatch)
    captured: list[dict[str, Any]] = []

    class FakeTable:
        def query(self, **kwargs: Any) -> dict[str, Any]:
            captured.append(kwargs)
            if kwargs["ScanIndexForward"]:
                return {
                    "Items": [
                        {"PK": "POST#p1", "SK": "COMMENT#2026-12-27T12:00:01+00:00#c01"},
                        {"PK": "POST#p1", "SK": "COMMENT#2026-12-27T12:00:02+00:00#c02"},
                    ]
                }
            return {
                "Items": [
                    {"PK": "POST#p1", "SK": "COMMENT#2026-12-27T12:00:10+00:00#c10"},
                    {"PK": "POST#p1", "SK": "COMMENT#2026-12-27T12:00:09+00:00#c09"},
                    {"PK": "POST#p1", "SK": "COMMENT#2026-12-27T12:00:08+00:00#c08"},
                ]
            }

    table = _make_mock_boto_table(
        fake_table=FakeTable(),
        fake_resource=None,
        fake_client=None,
        clock=lambda: 1000.0,
    )
    items_desc = await table.query(
        "POST#p1",
        sk_prefix="COMMENT#",
        exclusive_start_sk="COMMENT#2026-12-27T12:00:10+00:00#c10",
        limit=2,
        scan_forward=False,
    )
    assert len(captured) == 1
    assert captured[0]["Limit"] == 3
    assert captured[0]["KeyConditionExpression"].expr == (
        "AND",
        ("eq", "PK", "POST#p1"),
        ("between", "SK", "COMMENT#", "COMMENT#2026-12-27T12:00:10+00:00#c10"),
    )
    assert [i["SK"] for i in items_desc] == [
        "COMMENT#2026-12-27T12:00:09+00:00#c09",
        "COMMENT#2026-12-27T12:00:08+00:00#c08",
    ]

    items_asc = await table.query(
        "POST#p1",
        sk_prefix="COMMENT#",
        exclusive_start_sk="COMMENT#2026-12-27T12:00:01+00:00#c01",
        limit=2,
        scan_forward=True,
    )
    assert captured[1]["KeyConditionExpression"].expr == (
        "AND",
        ("eq", "PK", "POST#p1"),
        ("between", "SK", "COMMENT#2026-12-27T12:00:01+00:00#c01", "COMMENT#\uffff"),
    )
    assert [i["SK"] for i in items_asc] == [
        "COMMENT#2026-12-27T12:00:02+00:00#c02",
    ]


@pytest.mark.asyncio
async def test_boto3_batch_get_item_over_120_and_retries() -> None:
    calls: list[int] = []

    class FakeResource:
        def batch_get_item(self, RequestItems: dict[str, Any]) -> dict[str, Any]:
            req_keys = RequestItems["test-table"]["Keys"]
            calls.append(len(req_keys))
            if len(calls) == 1:
                return {
                    "Responses": {
                        "test-table": [{"PK": k["PK"], "SK": k["SK"]} for k in req_keys[:-2]]
                    },
                    "UnprocessedKeys": {
                        "test-table": {"Keys": req_keys[-2:]}
                    },
                }
            return {
                "Responses": {
                    "test-table": [{"PK": k["PK"], "SK": k["SK"]} for k in req_keys]
                }
            }

    table = _make_mock_boto_table(
        fake_table=None,
        fake_resource=FakeResource(),
        fake_client=None,
        clock=lambda: 1000.0,
    )
    keys = [(f"USER#u{i}", "PROFILE") for i in range(125)]
    results = await table.batch_get_item(keys)
    assert len(results) == 125
    assert calls == [100, 2, 25]


@pytest.mark.asyncio
async def test_atomic_likes_and_comments_nonexistent_post() -> None:
    table = InMemoryDynamoTable()
    likes = DynamoLikeRepository(table)
    comments = DynamoCommentRepository(table)

    await likes.add(Like(user_id="u1", post_id="missing", created_at=_now()))
    assert await likes.count_by_post("missing") == 0
    assert (await table.get_item("POST#missing", "LIKE#u1")) is None
    assert (await table.get_item("POST#missing", "META")) is None

    await likes.remove("u1", "missing")
    assert (await table.get_item("POST#missing", "META")) is None

    with pytest.raises(NotFoundError):
        await comments.add(
            Comment(
                id="c1",
                post_id="missing",
                user_id="u1",
                content="No existe",
                created_at=_now(),
            )
        )
    assert await comments.list_by_post("missing", None, 10) == []
    assert (await table.get_item("POST#missing", "META")) is None


@pytest.mark.asyncio
async def test_bounded_token_search_and_batch_writes() -> None:
    batch_calls: list[int] = []

    class TrackingTable(InMemoryDynamoTable):
        async def batch_write_items(self, items: list[dict[str, Any]]) -> None:
            batch_calls.append(len(items))
            await super().batch_write_items(items)

    table = TrackingTable()
    repo = DynamoProductRepository(table)
    tokens = _tokenize(
        "Galleta de Avena con Miel para la Mañana sin Azucar y Proteina Natural Extra Fibra MarcaZ"
    )
    assert len(tokens) <= 8
    assert "de" not in tokens
    assert "con" not in tokens
    assert "para" not in tokens
    assert "gal" in tokens

    product = Product(
        id="pr-bound",
        name="Galleta de Avena con Miel para la Mañana sin Azucar Extra Fibra",
        brand="MarcaZ",
        fingerprint="fp-bound",
        created_at=_now(),
        score=75,
        classification="good",
        category="snacks",
    )
    await repo.add(product)
    assert len(batch_calls) == 1
    assert batch_calls[0] <= 8
    found_prefix = await repo.search("gal", None, 10)
    assert [p.id for p in found_prefix] == ["pr-bound"]
    found_word = await repo.search("avena", None, 10)
    assert [p.id for p in found_word] == ["pr-bound"]


@pytest.mark.asyncio
async def test_boto3_batch_write_items_chunks_25_and_retries() -> None:
    calls: list[int] = []

    class FakeResource:
        def batch_write_item(self, RequestItems: dict[str, Any]) -> dict[str, Any]:
            reqs = RequestItems["test-table"]
            calls.append(len(reqs))
            if len(calls) == 1:
                return {"UnprocessedItems": {"test-table": reqs[-3:]}}
            return {"UnprocessedItems": {}}

    table = _make_mock_boto_table(
        fake_table=None,
        fake_resource=FakeResource(),
        fake_client=None,
        clock=lambda: 1000.0,
    )
    items = [{"PK": f"TOKEN#t{i}", "SK": "S", "product_id": "p1"} for i in range(30)]
    await table.batch_write_items(items)
    assert calls == [25, 3, 5]


@pytest.mark.asyncio
async def test_post_delete_cleans_comments_and_likes() -> None:
    table = InMemoryDynamoTable()
    posts = DynamoPostRepository(table)
    comments = DynamoCommentRepository(table)
    likes = DynamoLikeRepository(table)
    base = _now()
    post = Post(
        id="p-del",
        user_id="u1",
        content="Borrar esto",
        image_id=None,
        product_id=None,
        created_at=base,
        post_type="discovery",
    )
    await posts.add(post)
    for idx in range(5):
        await comments.add(
            Comment(
                id=f"c{idx}",
                post_id="p-del",
                user_id=f"u{idx}",
                content="hi",
                created_at=base + timedelta(seconds=idx),
            )
        )
        await likes.add(Like(user_id=f"u{idx}", post_id="p-del", created_at=base))

    await posts.delete(post)
    assert (await posts.get("p-del")) is None
    assert await comments.list_by_post("p-del", None, 50) == []
    assert await table.query("POST#p-del", sk_prefix="LIKE#", limit=50) == []


@pytest.mark.asyncio
async def test_verification_summary_paginates_over_500_votes() -> None:
    table = InMemoryDynamoTable()
    verif = DynamoProductVerificationRepository(table)
    base = _now()
    for idx in range(520):
        await verif.upsert(
            ProductVerification(
                user_id=f"u{idx:04d}",
                product_id="pr-big",
                verdict="confirm" if idx < 510 else "dispute",
                notes=None,
                suggested_correction=None,
                created_at=base,
            )
        )
    summary = await verif.get_summary("pr-big", user_id="u0515")
    assert summary.confirms_count == 510
    assert summary.disputes_count == 10
    assert summary.user_verdict == "dispute"
    assert summary.status == "disputed"


@pytest.mark.asyncio
async def test_rate_limit_single_call_atomic_ttl() -> None:
    now_ts = [1000.0]
    update_calls: list[dict[str, Any]] = []

    class CountingTable(InMemoryDynamoTable):
        async def update_item(self, pk: str, sk: str, **kwargs: Any) -> dict[str, Any] | None:
            update_calls.append({"pk": pk, "sk": sk, **kwargs})
            return await super().update_item(pk, sk, **kwargs)

    table = CountingTable(clock=lambda: now_ts[0])
    rl = DynamoRateLimitStore(table, clock=lambda: now_ts[0])

    assert await rl.increment("posts:u1", ttl_seconds=60) == 1
    assert len(update_calls) == 1
    assert update_calls[0]["add_values"] == {"count": 1}
    assert update_calls[0]["set_if_not_exists"] == {"ttl": 1060}

    now_ts[0] = 1020.0
    assert await rl.increment("posts:u1", ttl_seconds=60) == 2
    assert len(update_calls) == 2
    stored = await table.get_item("RL#posts:u1", "CNT")
    assert stored is not None and stored["ttl"] == 1060

    now_ts[0] = 1061.0
    assert await rl.increment("posts:u1", ttl_seconds=60) == 1


@pytest.mark.asyncio
async def test_media_registry_lifecycle() -> None:
    now_ts = [1000.0]
    table = InMemoryDynamoTable(clock=lambda: now_ts[0])
    registry = DynamoMediaRegistry(table, clock=lambda: now_ts[0])

    await registry.register_pending("img-1", "u1", ttl_seconds=300)
    pending = await registry.get("img-1")
    assert pending is not None
    assert pending["status"] == "pending"
    assert pending["owner_id"] == "u1"
    assert pending["ttl"] == 1300

    ready = await registry.mark_ready("img-1")
    assert ready is not None and ready["status"] == "ready"

    failed = await registry.mark_failed("img-1")
    assert failed is not None and failed["status"] == "failed"

    attached = await registry.mark_attached("img-1")
    assert attached is not None
    assert attached["status"] == "attached"
    assert "ttl" not in attached

    now_ts[0] = 5000.0
    persisted = await registry.get("img-1")
    assert persisted is not None and persisted["status"] == "attached"

    assert await registry.delete("img-1") is True
    assert (await registry.get("img-1")) is None
