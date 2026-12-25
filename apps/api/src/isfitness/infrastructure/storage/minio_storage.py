"""MinioStorage — imágenes en S3/MinIO (puertos ImageStorage/PostImageStorage).

- save_image (análisis): degradación silenciosa — si MinIO no responde
  (dev sin contenedor, red caída, credenciales malas), se registra un
  warning y se devuelve None; el análisis sigue su curso. La clave es
  `analysis/{uuid4}`.
- save_post_image/get_post_image (POST/GET /images): sin degradación —
  si MinIO falla, la excepción sube y el endpoint responde 500; si la
  imagen no existe, get devuelve None (404 IMAGE_NOT_FOUND). La clave es
  `images/{image_id}` con image_id estilo cuid2 (25 chars, domain/ids.py).
"""
from __future__ import annotations

import asyncio
import io
import logging
import threading
from uuid import uuid4

from minio import Minio
from minio.error import S3Error

from isfitness.domain.ids import new_id
from isfitness.domain.ports.storage import StoredImage

logger = logging.getLogger(__name__)

_POST_IMAGE_PREFIX = "images"


class MinioStorage:
    def __init__(
        self,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        secure: bool = False,
    ) -> None:
        self._endpoint = endpoint
        self._access_key = access_key
        self._secret_key = secret_key
        self._bucket = bucket
        self._secure = secure
        self._client_instance: Minio | None = None
        self._bucket_ready = False
        self._lock = threading.Lock()

    def _client(self) -> Minio:
        if self._client_instance is None:
            with self._lock:
                if self._client_instance is None:
                    self._client_instance = Minio(
                        self._endpoint,
                        access_key=self._access_key,
                        secret_key=self._secret_key,
                        secure=self._secure,
                    )
        return self._client_instance

    def _ensure_bucket(self, client: Minio) -> None:
        if self._bucket_ready:
            return
        with self._lock:
            if self._bucket_ready:
                return
            if not client.bucket_exists(self._bucket):
                client.make_bucket(self._bucket)
            self._bucket_ready = True

    # -- ImageStorage (análisis): degradación silenciosa -------------------

    async def save_image(self, data: bytes, content_type: str) -> str | None:
        try:
            return await asyncio.to_thread(self._upload, data, content_type)
        except Exception as exc:  # MinIO ausente u opción cualquiera: no romper el flujo.
            logger.warning("MinIO no disponible; se omite el guardado de imagen: %s", exc)
            return None

    def _upload(self, data: bytes, content_type: str) -> str:
        client = self._client()
        self._ensure_bucket(client)
        key = f"analysis/{uuid4()}"
        client.put_object(
            self._bucket,
            key,
            io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        )
        return key

    # -- PostImageStorage (posts): sin degradación --------------------------

    async def save_post_image(self, data: bytes, content_type: str) -> str:
        # Excepciones de MinIO propagan → 500 INTERNAL_ERROR (handler genérico).
        return await asyncio.to_thread(self._put_post_image, data, content_type)

    def _put_post_image(self, data: bytes, content_type: str) -> str:
        client = self._client()
        self._ensure_bucket(client)
        image_id = new_id()
        client.put_object(
            self._bucket,
            f"{_POST_IMAGE_PREFIX}/{image_id}",
            io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        )
        return image_id

    async def exists_post_image(self, image_id: str) -> bool:
        return await asyncio.to_thread(self._exists_post_image, image_id)

    def _exists_post_image(self, image_id: str) -> bool:
        client = self._client()
        key = f"{_POST_IMAGE_PREFIX}/{image_id}"
        try:
            client.stat_object(self._bucket, key)
            return True
        except S3Error as exc:
            if exc.code in ("NoSuchKey", "NoSuchObject"):
                return False
            raise

    async def get_post_image(self, image_id: str) -> StoredImage | None:
        return await asyncio.to_thread(self._read_post_image, image_id)

    def _read_post_image(self, image_id: str) -> StoredImage | None:
        client = self._client()
        key = f"{_POST_IMAGE_PREFIX}/{image_id}"
        try:
            stat = client.stat_object(self._bucket, key)
            response = client.get_object(self._bucket, key)
            try:
                return StoredImage(
                    data=response.read(),
                    content_type=stat.content_type or "application/octet-stream",
                )
            finally:
                response.close()
                response.release_conn()
        except S3Error as exc:
            if exc.code in ("NoSuchKey", "NoSuchObject"):
                return None
            raise
