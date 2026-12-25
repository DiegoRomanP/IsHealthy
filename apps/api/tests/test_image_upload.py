"""Validación multipart de imágenes: tipo, tamaño, vacío y magic bytes."""
from __future__ import annotations

import pytest

from isfitness.application.errors import (
    BusinessValidationError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from isfitness.presentation import image_upload
from isfitness.presentation.image_upload import (
    detect_image_content_type,
    read_validated_image,
)

JPEG = b"\xff\xd8\xff\xe0" + b"jpeg-body"
PNG = b"\x89PNG\r\n\x1a\n" + b"png-body"
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"webp-body"


class _FakeUpload:
    def __init__(
        self, data: bytes, content_type: str, *, size: int | None = None
    ) -> None:
        self._data = data
        self.content_type = content_type
        self.size = len(data) if size is None else size
        self.read_calls = 0

    async def read(self, size: int = -1) -> bytes:
        self.read_calls += 1
        chunk = self._data if size is None or size < 0 else self._data[:size]
        self._data = self._data[len(chunk) :]
        return chunk


@pytest.mark.parametrize(
    ("data", "content_type"),
    [(JPEG, "image/jpeg"), (PNG, "image/png"), (WEBP, "image/webp")],
)
async def test_acepta_formatos_validos(data, content_type):
    result, detected = await read_validated_image(
        _FakeUpload(data, content_type)
    )
    assert result == data
    assert detected == content_type


def test_detecta_magic_bytes():
    assert detect_image_content_type(JPEG) == "image/jpeg"
    assert detect_image_content_type(PNG) == "image/png"
    assert detect_image_content_type(WEBP) == "image/webp"
    assert detect_image_content_type(b"not-an-image") is None


async def test_content_type_no_soportado_415():
    upload = _FakeUpload(JPEG, "image/gif")
    with pytest.raises(UnsupportedMediaTypeError):
        await read_validated_image(upload)
    assert upload.read_calls == 0


async def test_magic_bytes_no_coincide_con_content_type_415():
    with pytest.raises(UnsupportedMediaTypeError):
        await read_validated_image(_FakeUpload(JPEG, "image/png"))


async def test_bytes_desconocidos_415():
    with pytest.raises(UnsupportedMediaTypeError):
        await read_validated_image(_FakeUpload(b"texto plano", "image/jpeg"))


async def test_imagen_vacia_400():
    with pytest.raises(BusinessValidationError):
        await read_validated_image(_FakeUpload(b"", "image/jpeg", size=0))


async def test_tamano_declarado_mayor_413_sin_leer():
    upload = _FakeUpload(JPEG, "image/jpeg", size=8 * 1024 * 1024 + 1)
    with pytest.raises(PayloadTooLargeError):
        await read_validated_image(upload)
    assert upload.read_calls == 0


async def test_stream_real_mayor_413_cortado_en_chunks(monkeypatch):
    monkeypatch.setattr(image_upload, "MAX_IMAGE_BYTES", 16)
    data = b"\xff\xd8\xff" + b"a" * 20
    upload = _FakeUpload(data, "image/jpeg", size=4)  # tamaño declarado mentido
    with pytest.raises(PayloadTooLargeError):
        await read_validated_image(upload)
    assert upload.read_calls == 1  # corta en cuanto supera el máximo
