from __future__ import annotations

import io

import pytest
from PIL import Image

from isfitness.infrastructure.storage.s3_presigned_storage import S3PresignedStorage
import sys
from pathlib import Path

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


def _make_jpeg_bytes(width: int = 1600, height: int = 1200) -> bytes:
    img = Image.new("RGB", (width, height), color=(120, 180, 90))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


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


def test_media_processor_generates_thumb_and_full_webp() -> None:
    s3 = FakeS3Client()
    s3.objects["uploads/pending/u1/img123.jpg"] = _make_jpeg_bytes()

    result = media_handler.handler(
        {
            "Records": [
                {
                    "s3": {
                        "bucket": {"name": "bucket"},
                        "object": {"key": "uploads/pending/u1/img123.jpg"},
                    }
                }
            ]
        },
        s3_client=s3,
    )
    assert result["processed"] == [
        {
            "full_key": "media/full/img123.webp",
            "thumb_key": "media/thumb/img123.webp",
        }
    ]
    with Image.open(io.BytesIO(s3.objects["media/thumb/img123.webp"])) as thumb:
        assert max(thumb.size) <= 400
    with Image.open(io.BytesIO(s3.objects["media/full/img123.webp"])) as full:
        assert max(full.size) <= 1200
