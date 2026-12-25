from __future__ import annotations

import struct

from fastapi import UploadFile

from isfitness.application.errors import (
    BusinessValidationError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)

MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_CONTENT_TYPES = ("image/jpeg", "image/png", "image/webp")
_READ_CHUNK_BYTES = 64 * 1024

_JPEG_DROP_MARKERS = frozenset({0xE1, 0xED, 0xFE})
_JPEG_STANDALONE_MARKERS = frozenset({0x01, 0xD8, 0xD9, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7})
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_DROP_CHUNKS = frozenset({b"eXIf", b"tEXt", b"iTXt", b"zTXt"})
_WEBP_DROP_CHUNKS = frozenset({b"EXIF", b"XMP "})


def detect_image_content_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(_PNG_SIGNATURE):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _strip_jpeg_metadata(data: bytes) -> bytes:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return data
    out = bytearray(b"\xff\xd8")
    pos = 2
    length = len(data)
    while pos < length:
        if data[pos] != 0xFF:
            out.extend(data[pos:])
            break
        marker_start = pos
        while pos < length and data[pos] == 0xFF:
            pos += 1
        if pos >= length:
            out.extend(data[marker_start:])
            break
        marker = data[pos]
        pos += 1
        if marker in _JPEG_STANDALONE_MARKERS:
            out.extend(data[marker_start:pos])
            if marker == 0xD9:
                out.extend(data[pos:])
                break
            continue
        if marker == 0xDA:
            out.extend(data[marker_start:])
            break
        if pos + 2 > length:
            out.extend(data[marker_start:])
            break
        seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > length:
            out.extend(data[marker_start:])
            break
        seg_end = pos + seg_len
        if marker not in _JPEG_DROP_MARKERS:
            out.extend(data[marker_start:seg_end])
        pos = seg_end
    return bytes(out)


def _strip_png_metadata(data: bytes) -> bytes:
    if not data.startswith(_PNG_SIGNATURE):
        return data
    out = bytearray(_PNG_SIGNATURE)
    pos = len(_PNG_SIGNATURE)
    length = len(data)
    removed = False
    while pos < length:
        if pos + 8 > length:
            out.extend(data[pos:])
            break
        chunk_len = struct.unpack(">I", data[pos : pos + 4])[0]
        chunk_type = data[pos + 4 : pos + 8]
        chunk_end = pos + 12 + chunk_len
        if chunk_end > length:
            out.extend(data[pos:])
            break
        if chunk_type in _PNG_DROP_CHUNKS:
            removed = True
        else:
            out.extend(data[pos:chunk_end])
        pos = chunk_end
    return bytes(out) if removed else data


def _strip_webp_metadata(data: bytes) -> bytes:
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return data
    body = bytearray()
    pos = 12
    length = len(data)
    removed = False
    while pos < length:
        if pos + 8 > length:
            return data
        chunk_type = data[pos : pos + 4]
        chunk_size = struct.unpack("<I", data[pos + 4 : pos + 8])[0]
        data_end = pos + 8 + chunk_size
        if data_end > length:
            return data
        padded_end = min(data_end + (chunk_size & 1), length)
        if chunk_type in _WEBP_DROP_CHUNKS:
            removed = True
        else:
            body.extend(data[pos:padded_end])
        pos = padded_end
    if not removed:
        return data
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WEBP" + bytes(body)


def strip_image_metadata(data: bytes, content_type: str) -> bytes:
    if content_type == "image/jpeg":
        return _strip_jpeg_metadata(data)
    if content_type == "image/png":
        return _strip_png_metadata(data)
    if content_type == "image/webp":
        return _strip_webp_metadata(data)
    return data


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
    return strip_image_metadata(data, declared_type), declared_type
