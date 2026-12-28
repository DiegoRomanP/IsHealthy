from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI

from isfitness.infrastructure.config import Settings
from isfitness.infrastructure.persistence.dynamodb import (
    DynamoMediaRegistry,
    DynamoRateLimitStore,
    InMemoryDynamoTable,
)
from isfitness.infrastructure.rate_limit import RateLimitMiddleware
from isfitness.infrastructure.storage.s3_presigned_storage import S3PresignedStorage
from isfitness.main import app
from isfitness.presentation.dependencies import (
    get_dynamo_table,
    get_post_image_storage,
    get_settings_dep,
    get_storage,
)


class _FakeS3Client:
    def __init__(self) -> None:
        self.presigned_calls: list[dict[str, Any]] = []
        self.deleted_keys: list[str] = []
        self.objects: dict[str, bytes] = {}

    def generate_presigned_url(
        self, ClientMethod: str, Params: dict[str, Any], ExpiresIn: int
    ) -> str:
        self.presigned_calls.append(
            {"method": ClientMethod, "params": Params, "expires_in": ExpiresIn}
        )
        return f"https://s3.test.local/{Params['Bucket']}/{Params['Key']}?sig=fake"

    def put_object(
        self, Bucket: str, Key: str, Body: bytes, ContentType: str
    ) -> dict[str, Any]:
        self.objects[Key] = Body
        return {"ETag": "fake"}

    def delete_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        self.deleted_keys.append(Key)
        self.objects.pop(Key, None)
        return {}


async def test_dynamodb_end_to_end_social_media_and_feed_flow() -> None:
    table = InMemoryDynamoTable()
    fake_s3 = _FakeS3Client()
    media_registry = DynamoMediaRegistry(table)
    storage = S3PresignedStorage(
        bucket="test-bucket",
        cloudfront_domain="cdn.test.local",
        region_name="us-east-1",
        client=fake_s3,
        media_registry=media_registry,
    )
    settings = Settings(
        db_backend="dynamodb",
        cloudfront_domain="cdn.test.local",
        s3_bucket="test-bucket",
        sqs_queue_url="https://sqs.local/q",
        jwt_secret="test-secret-dynamodb",
    )

    app.dependency_overrides[get_settings_dep] = lambda: settings
    app.dependency_overrides[get_dynamo_table] = lambda: table
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_post_image_storage] = lambda: storage

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            reg1 = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "ana@ejemplo.com",
                    "password": "Password123!",
                    "username": "ana_dynamo",
                },
            )
            assert reg1.status_code == 201

            login1 = await client.post(
                "/api/v1/auth/login",
                json={"email": "ana@ejemplo.com", "password": "Password123!"},
            )
            assert login1.status_code == 200
            token1 = login1.json()["token"]
            headers1 = {"Authorization": f"Bearer {token1}"}

            reg2 = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "bob@ejemplo.com",
                    "password": "Password123!",
                    "username": "bob_dynamo",
                },
            )
            assert reg2.status_code == 201
            token2 = reg2.json()["token"]
            headers2 = {"Authorization": f"Bearer {token2}"}

            presign = await client.post(
                "/api/v1/images/presign",
                headers=headers1,
                json={"content_type": "image/jpeg", "size_bytes": 12345},
            )
            assert presign.status_code == 201
            presign_data = presign.json()
            image_id = presign_data["image_id"]
            assert presign_data["upload_url"].startswith("https://s3.test.local/test-bucket/uploads/pending/")
            assert presign_data["public_url"] == f"https://cdn.test.local/media/full/{image_id}.webp"
            assert presign_data["thumb_url"] == f"https://cdn.test.local/media/thumb/{image_id}.webp"

            pending_record = await media_registry.get(image_id)
            assert pending_record is not None
            assert pending_record["status"] == "pending"

            stolen = await client.post(
                "/api/v1/posts",
                headers=headers2,
                json={"content": "intento robar imagen", "image_id": image_id},
            )
            assert stolen.status_code == 404
            assert stolen.json()["code"] == "IMAGE_NOT_FOUND"

            post1 = await client.post(
                "/api/v1/posts",
                headers={**headers1, "Idempotency-Key": "k-1"},
                json={"content": "Mi post en DynamoDB", "image_id": image_id},
            )
            assert post1.status_code == 201
            post_id = post1.json()["post"]["id"]

            attached_record = await media_registry.get(image_id)
            assert attached_record is not None
            assert attached_record["status"] == "attached"
            assert "ttl" not in attached_record

            post1_replay = await client.post(
                "/api/v1/posts",
                headers={**headers1, "Idempotency-Key": "k-1"},
                json={"content": "Mi post en DynamoDB", "image_id": image_id},
            )
            assert post1_replay.status_code == 201
            assert post1_replay.json()["post"]["id"] == post_id

            like1 = await client.post(
                f"/api/v1/posts/{post_id}/like", headers=headers1
            )
            assert like1.status_code == 201
            assert like1.json()["likes_count"] == 1
            assert like1.json()["liked_by_me"] is True

            like2 = await client.post(
                f"/api/v1/posts/{post_id}/like", headers=headers1
            )
            assert like2.status_code == 201
            assert like2.json()["likes_count"] == 1

            comment1 = await client.post(
                f"/api/v1/posts/{post_id}/comments",
                headers={**headers1, "Idempotency-Key": "c-1"},
                json={"content": "Primer comentario"},
            )
            assert comment1.status_code == 201
            comment_id = comment1.json()["comment"]["id"]

            comment1_replay = await client.post(
                f"/api/v1/posts/{post_id}/comments",
                headers={**headers1, "Idempotency-Key": "c-1"},
                json={"content": "Primer comentario"},
            )
            assert comment1_replay.status_code == 201
            assert comment1_replay.json()["comment"]["id"] == comment_id

            feed_resp = await client.get("/api/v1/feed", headers=headers1)
            assert feed_resp.status_code == 200
            assert (
                feed_resp.headers.get("cache-control")
                == "private, max-age=15, stale-while-revalidate=60"
            )
            posts = feed_resp.json()["posts"]
            assert len(posts) == 1
            assert posts[0]["id"] == post_id
            assert posts[0]["likes_count"] == 1
            assert posts[0]["comments_count"] == 1
            assert posts[0]["liked_by_me"] is True

            deleted = await client.delete(
                f"/api/v1/posts/{post_id}", headers=headers1
            )
            assert deleted.status_code == 204
            assert f"media/full/{image_id}.webp" in fake_s3.deleted_keys
            assert f"media/thumb/{image_id}.webp" in fake_s3.deleted_keys
            assert await media_registry.get(image_id) is None
    finally:
        app.dependency_overrides.clear()


async def test_rate_limit_middleware_with_dynamo_counter_store() -> None:
    table = InMemoryDynamoTable()
    store = DynamoRateLimitStore(table)
    test_app = FastAPI()
    test_app.add_middleware(
        RateLimitMiddleware,
        counter_store=store,
        jwt_secret="s",
    )

    @test_app.post("/api/v1/posts")
    async def create_post_stub() -> dict[str, bool]:
        return {"ok": True}

    transport = httpx.ASGITransport(app=test_app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as client:
        for _ in range(30):
            resp = await client.post("/api/v1/posts")
            assert resp.status_code == 200
        limited = await client.post("/api/v1/posts")
        assert limited.status_code == 429
        assert limited.json()["code"] == "RATE_LIMITED"
        assert limited.headers.get("retry-after") is not None
