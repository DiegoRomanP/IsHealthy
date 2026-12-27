"""Puertos de almacenamiento de imágenes.

- ImageStorage: sube la imagen original de un análisis (MinIO/S3 en infra).
  Devuelve la clave bajo la que quedó guardada, o None si el almacenamiento
  no está disponible (degradación silenciosa: el análisis no se cancela).

- PostImageStorage: subida/lectura de imágenes de posts (POST /images,
  GET /images/{image_id}). A diferencia del análisis, aquí el guardado es
  el propósito del endpoint: si el almacenamiento falla, el error sube
  (500 INTERNAL_ERROR) en lugar de degradarse en silencio.
"""
from __future__ import annotations

from typing import NamedTuple, Protocol


class StoredImage(NamedTuple):
    data: bytes
    content_type: str


class PresignedUpload(NamedTuple):
    image_id: str
    upload_url: str
    expires_in: int
    public_url: str
    thumb_url: str


class IdempotencyStore(Protocol):
    async def get(self, scope: str, key: str) -> bytes | None: ...

    async def save(
        self, scope: str, key: str, payload: bytes, ttl_seconds: int = 86400
    ) -> bool: ...


class ImageStorage(Protocol):
    async def save_image(self, data: bytes, content_type: str) -> str | None: ...


class PostImageStorage(Protocol):
    """Clave de objeto: `images/{image_id}` con image_id estilo cuid2."""

    async def save_post_image(self, data: bytes, content_type: str) -> str:
        """Guarda la imagen y devuelve el image_id generado."""

    async def get_post_image(self, image_id: str) -> StoredImage | None:
        """Bytes + Content-Type de la imagen, o None si no existe."""

    async def exists_post_image(self, image_id: str) -> bool: ...
