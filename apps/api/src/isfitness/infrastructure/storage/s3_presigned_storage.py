from __future__ import annotations

import asyncio
from typing import Any

from isfitness.domain.ids import new_id
from isfitness.domain.ports.storage import PresignedUpload, StoredImage

_PENDING_PREFIX = "uploads/pending"
_FULL_PREFIX = "media/full"
_THUMB_PREFIX = "media/thumb"


class S3PresignedStorage:
    def __init__(
        self,
        bucket: str,
        *,
        cloudfront_domain: str = "",
        presign_expires_s: int = 300,
        client: Any | None = None,
        region_name: str = "us-east-1",
    ) -> None:
        self._bucket = bucket
        self._cloudfront_domain = cloudfront_domain.rstrip("/")
        self._presign_expires_s = presign_expires_s
        self._client_instance = client
        self._region_name = region_name

    def _client(self) -> Any:
        if self._client_instance is None:
            import boto3

            self._client_instance = boto3.client("s3", region_name=self._region_name)
        return self._client_instance

    def _public_url(self, key: str) -> str:
        if self._cloudfront_domain:
            return f"https://{self._cloudfront_domain}/{key}"
        return f"https://{self._bucket}.s3.{self._region_name}.amazonaws.com/{key}"

    async def create_presigned_upload(
        self, user_id: str, content_type: str, size_bytes: int
    ) -> PresignedUpload:
        image_id = new_id()
        key = f"{_PENDING_PREFIX}/{user_id}/{image_id}"
        client = self._client()
        url = await asyncio.to_thread(
            client.generate_presigned_url,
            "put_object",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                "ContentType": content_type,
                "ContentLength": size_bytes,
            },
            ExpiresIn=self._presign_expires_s,
        )
        return PresignedUpload(
            image_id=image_id,
            upload_url=str(url),
            expires_in=self._presign_expires_s,
            public_url=self._public_url(f"{_FULL_PREFIX}/{image_id}.webp"),
            thumb_url=self._public_url(f"{_THUMB_PREFIX}/{image_id}.webp"),
        )

    async def is_owned_by(self, image_id: str, user_id: str) -> bool:
        client = self._client()
        key = f"{_PENDING_PREFIX}/{user_id}/{image_id}"
        try:
            await asyncio.to_thread(client.head_object, Bucket=self._bucket, Key=key)
            return True
        except Exception:
            return False

    async def save_image(self, data: bytes, content_type: str) -> str | None:
        try:
            return await self.save_post_image(data, content_type)
        except Exception:
            return None

    async def save_post_image(self, data: bytes, content_type: str) -> str:
        image_id = new_id()
        key = f"{_FULL_PREFIX}/{image_id}.webp"
        client = self._client()
        await asyncio.to_thread(
            client.put_object,
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return image_id

    async def exists_post_image(self, image_id: str) -> bool:
        client = self._client()
        for key in (f"{_FULL_PREFIX}/{image_id}.webp", f"images/{image_id}"):
            try:
                await asyncio.to_thread(client.head_object, Bucket=self._bucket, Key=key)
                return True
            except Exception:
                continue
        return False

    async def get_post_image(self, image_id: str) -> StoredImage | None:
        client = self._client()
        for key in (f"{_FULL_PREFIX}/{image_id}.webp", f"images/{image_id}"):
            try:
                resp = await asyncio.to_thread(
                    client.get_object, Bucket=self._bucket, Key=key
                )
                body = resp["Body"].read()
                content_type = str(resp.get("ContentType") or "image/webp")
                return StoredImage(data=body, content_type=content_type)
            except Exception:
                continue
        return None

    async def delete_post_image(self, image_id: str) -> None:
        client = self._client()
        for key in (
            f"{_FULL_PREFIX}/{image_id}.webp",
            f"{_THUMB_PREFIX}/{image_id}.webp",
        ):
            try:
                await asyncio.to_thread(
                    client.delete_object, Bucket=self._bucket, Key=key
                )
            except Exception:
                continue
