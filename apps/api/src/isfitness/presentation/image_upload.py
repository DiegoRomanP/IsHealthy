"""Validación común de multipart de imagen (análisis y /images).

- Valida Content-Type declarado (JPEG/PNG/WebP).
- Rechaza tamaños declarados o reales > 8 MB.
- Lee en chunks (64 KB) y corta en cuanto supera el máximo; el contenido
  se acumula en memoria solo hasta el límite de 8 MB.
- Verifica magic bytes y que coincidan con el Content-Type declarado.
"""
from __future__ import annotations

from fastapi import UploadFile

from isfitness.application.errors import (
    BusinessValidationError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)

MAX_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB (.docs/backend/api.md §9, §11)
ALLOWED_CONTENT_TYPES = ("image/jpeg", "image/png", "image/webp")
_READ_CHUNK_BYTES = 64 * 1024


def detect_image_content_type(data: bytes) -> str | None:
    """Detecta JPEG/PNG/WebP por magic bytes; None si no reconocido."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


async def read_validated_image(image: UploadFile) -> tuple[bytes, str]:
    declared_type = image.content_type or ""
    if declared_type not in ALLOWED_CONTENT_TYPES:
        raise UnsupportedMediaTypeError(
            "Formato no soportado: usa JPEG, PNG o WebP."
        )
    if image.size is not None and image.size > MAX_IMAGE_BYTES:
        raise PayloadTooLargeError("La imagen supera el máximo de 8 MB.")

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await image.read(_READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_IMAGE_BYTES:
            raise PayloadTooLargeError("La imagen supera el máximo de 8 MB.")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise BusinessValidationError("La imagen está vacía.")

    detected_type = detect_image_content_type(data)
    if detected_type is None:
        raise UnsupportedMediaTypeError(
            "Formato no soportado: usa JPEG, PNG o WebP."
        )
    if detected_type != declared_type:
        raise UnsupportedMediaTypeError(
            "El contenido de la imagen no coincide con el formato declarado."
        )
    return data, declared_type
