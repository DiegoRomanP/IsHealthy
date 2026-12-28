from __future__ import annotations

import io
import logging
import sys
from pathlib import Path

import pytest
from PIL import Image

from isfitness.infrastructure.storage.s3_presigned_storage import S3PresignedStorage

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "media-processor"))
import handler as media_handler


class FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.deleted: list[str] = []

    def generate_presigned_url(self, _op: str, Params: dict, ExpiresIn: int) -> str:
        return f"https://s3.local/{Params['Bucket']}/{Params['Key']}?exp={ExpiresIn}"

    def head_object(self, Bucket: str, Key: str) -> dict:
        if Key not in self.objects:
            raise KeyError(Key)
        return {"ContentLength": len(self.objects[Key])}

    def put_object(self, Bucket: str, Key: str, Body: bytes, **_kwargs: object) -> None:
        self.objects[Key] = Body

    def get_object(self, Bucket: str, Key: str) -> dict:
        if Key not in self.objects:
            raise KeyError(Key)
        return {"Body": io.BytesIO(self.objects[Key]), "ContentType": "image/webp"}

    def delete_object(self, Bucket: str, Key: str) -> None:
        self.deleted.append(Key)
        self.objects.pop(Key, None)


class FakeMediaRegistry:
    def __init__(self) -> None:
        self.records: dict[str, dict[str, str]] = {}

    async def register_pending(self, image_id: str, owner_id: str) -> None:
        self.records[image_id] = {"owner_id": owner_id, "status": "pending"}

    async def get(self, image_id: str) -> dict[str, str] | None:
        return self.records.get(image_id)

    async def mark_attached(self, image_id: str) -> None:
        if image_id in self.records:
            self.records[image_id]["status"] = "attached"

    async def delete(self, image_id: str) -> None:
        self.records.pop(image_id, None)


def _make_jpeg_bytes(width: int = 1600, height: int = 1200) -> bytes:
    img = Image.new("RGB", (width, height), color=(120, 180, 90))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def _s3_event(bucket: str, key: str) -> dict:
    return {
        "Records": [
            {
                "s3": {
                    "bucket": {"name": bucket},
                    "object": {"key": key},
                }
            }
        ]
    }


@pytest.mark.asyncio
async def test_presigned_upload_ownership_and_delete() -> None:
    s3 = FakeS3Client()
    storage = S3PresignedStorage("bucket", cloudfront_domain="cdn.example.com", client=s3)

    upload = await storage.create_presigned_upload("u1", "image/webp", 2048)
    assert upload.public_url.startswith("https://cdn.example.com/media/full/")
    assert upload.thumb_url.startswith("https://cdn.example.com/media/thumb/")

    s3.objects[f"uploads/pending/u1/{upload.image_id}"] = b"img"
    assert await storage.is_owned_by(upload.image_id, "u1") is True
    assert await storage.is_owned_by(upload.image_id, "u2") is False

    s3.objects[f"media/full/{upload.image_id}.webp"] = b"full"
    s3.objects[f"media/thumb/{upload.image_id}.webp"] = b"thumb"
    await storage.delete_post_image(upload.image_id)
    assert f"media/full/{upload.image_id}.webp" in s3.deleted
    assert f"media/thumb/{upload.image_id}.webp" in s3.deleted


@pytest.mark.asyncio
async def test_media_registry_race_free_lifecycle() -> None:
    s3 = FakeS3Client()
    registry = FakeMediaRegistry()
    storage = S3PresignedStorage(
        "bucket",
        cloudfront_domain="cdn.example.com",
        client=s3,
        media_registry=registry,
    )

    upload = await storage.create_presigned_upload("u1", "image/webp", 1024)
    assert registry.records[upload.image_id] == {"owner_id": "u1", "status": "pending"}
    assert await storage.is_owned_by(upload.image_id, "u1") is True
    assert await storage.is_owned_by(upload.image_id, "u2") is False
    assert await storage.exists_post_image(upload.image_id) is True

    await storage.mark_attached(upload.image_id)
    assert registry.records[upload.image_id]["status"] == "attached"
    assert await storage.exists_post_image(upload.image_id) is True

    registry.records[upload.image_id]["status"] = "failed"
    assert await storage.is_owned_by(upload.image_id, "u1") is False
    assert await storage.exists_post_image(upload.image_id) is False

    s3.objects[f"media/full/{upload.image_id}.webp"] = b"full"
    s3.objects[f"media/thumb/{upload.image_id}.webp"] = b"thumb"
    await storage.delete_post_image(upload.image_id)
    assert f"media/full/{upload.image_id}.webp" in s3.deleted
    assert f"media/thumb/{upload.image_id}.webp" in s3.deleted
    assert upload.image_id not in registry.records


@pytest.mark.asyncio
async def test_s3_fallback_logs_non_404_errors(caplog: pytest.LogCaptureFixture) -> None:
    class FailingS3(FakeS3Client):
        def head_object(self, Bucket: str, Key: str) -> dict:
            raise RuntimeError("AccessDenied")

    storage = S3PresignedStorage("bucket", client=FailingS3())
    with caplog.at_level(logging.WARNING):
        assert await storage.is_owned_by("img1", "u1") is False
    assert "AccessDenied" in caplog.text


def test_media_processor_generates_thumb_and_full_webp() -> None:
    assert Image.MAX_IMAGE_PIXELS == 16_000_000
    s3 = FakeS3Client()
    pending_key = "uploads/pending/u1/img123.jpg"
    s3.objects[pending_key] = _make_jpeg_bytes()
    updates: list[tuple[str, str]] = []

    result = media_handler.handler(
        _s3_event("bucket", pending_key),
        s3_client=s3,
        status_updater=lambda image_id, status: updates.append((image_id, status)),
    )
    assert result["processed"] == [
        {
            "full_key": "media/full/img123.webp",
            "thumb_key": "media/thumb/img123.webp",
        }
    ]
    assert pending_key not in s3.objects
    assert pending_key in s3.deleted
    assert updates == [("img123", "ready")]
    with Image.open(io.BytesIO(s3.objects["media/thumb/img123.webp"])) as thumb:
        assert max(thumb.size) <= 400
    with Image.open(io.BytesIO(s3.objects["media/full/img123.webp"])) as full:
        assert max(full.size) <= 1200


def test_media_processor_rejects_oversized_input() -> None:
    s3 = FakeS3Client()
    pending_key = "uploads/pending/u1/huge.jpg"
    s3.objects[pending_key] = b"x" * (media_handler.MAX_INPUT_BYTES + 1)
    updates: list[tuple[str, str]] = []

    result = media_handler.handler(
        _s3_event("bucket", pending_key),
        s3_client=s3,
        status_updater=lambda image_id, status: updates.append((image_id, status)),
    )
    assert result["processed"] == []
    assert pending_key not in s3.objects
    assert pending_key in s3.deleted
    assert updates == [("huge", "failed")]


def test_media_processor_rejects_corrupt_input() -> None:
    s3 = FakeS3Client()
    pending_key = "uploads/pending/u1/bad.jpg"
    s3.objects[pending_key] = b"not-a-valid-image"
    updates: list[tuple[str, str]] = []

    result = media_handler.handler(
        _s3_event("bucket", pending_key),
        s3_client=s3,
        status_updater=lambda image_id, status: updates.append((image_id, status)),
    )
    assert result["processed"] == []
    assert pending_key not in s3.objects
    assert pending_key in s3.deleted
    assert updates == [("bad", "failed")]


def test_media_processor_rejects_decompression_bomb(monkeypatch: pytest.MonkeyPatch) -> None:
    s3 = FakeS3Client()
    pending_key = "uploads/pending/u1/bomb.jpg"
    s3.objects[pending_key] = _make_jpeg_bytes(64, 64)
    updates: list[tuple[str, str]] = []

    def _raise_bomb(_data: bytes, _max_side: int, _quality: int) -> bytes:
        raise Image.DecompressionBombError("Image size exceeds limit")

    monkeypatch.setattr(media_handler, "render_webp_variant", _raise_bomb)
    result = media_handler.handler(
        _s3_event("bucket", pending_key),
        s3_client=s3,
        status_updater=lambda image_id, status: updates.append((image_id, status)),
    )
    assert result["processed"] == []
    assert pending_key not in s3.objects
    assert pending_key in s3.deleted
    assert updates == [("bomb", "failed")]
