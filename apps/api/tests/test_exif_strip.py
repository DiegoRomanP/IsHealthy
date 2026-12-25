from __future__ import annotations

import struct

from isfitness.presentation.image_upload import (
    read_validated_image,
    strip_image_metadata,
)


class _FakeUpload:
    def __init__(self, data: bytes, content_type: str) -> None:
        self._data = data
        self.content_type = content_type
        self.size = len(data)

    async def read(self, size: int = -1) -> bytes:
        chunk = self._data if size < 0 else self._data[:size]
        self._data = self._data[len(chunk) :]
        return chunk


def _jpeg_segment(marker: int, payload: bytes) -> bytes:
    return bytes([0xFF, marker]) + struct.pack(">H", len(payload) + 2) + payload


def _png_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + chunk_type + payload + b"\x00\x00\x00\x00"


def _webp_chunk(chunk_type: bytes, payload: bytes) -> bytes:
    pad = b"\x00" if len(payload) % 2 == 1 else b""
    return chunk_type + struct.pack("<I", len(payload)) + payload + pad


def _build_webp(chunks: list[bytes]) -> bytes:
    body = b"".join(chunks)
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WEBP" + body


def test_strip_jpeg_removes_app1_app13_com_preserves_app0_and_sos():
    app0 = _jpeg_segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
    app1 = _jpeg_segment(0xE1, b"Exif\x00\x00GPS-LAT-LON")
    app13 = _jpeg_segment(0xED, b"Photoshop 3.0\x00IPTC")
    com = _jpeg_segment(0xFE, b"secret-comment")
    app2 = _jpeg_segment(0xE2, b"ICC_PROFILE")
    sos_and_data = b"\xff\xda\x00\x08\x01\x01\x00\x00?\x00scan-entropy-bytes\xff\xd9"
    raw = b"\xff\xd8" + app0 + app1 + app13 + com + app2 + sos_and_data

    stripped = strip_image_metadata(raw, "image/jpeg")

    assert stripped == b"\xff\xd8" + app0 + app2 + sos_and_data
    assert b"GPS-LAT-LON" not in stripped
    assert b"IPTC" not in stripped
    assert b"secret-comment" not in stripped
    assert b"scan-entropy-bytes" in stripped


def test_strip_png_removes_exif_and_text_chunks_preserves_image_chunks():
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = _png_chunk(b"IHDR", b"\x00" * 13)
    exif = _png_chunk(b"eXIf", b"GPS-DATA")
    text_chunk = _png_chunk(b"tEXt", b"Author\x00Alice")
    itxt = _png_chunk(b"iTXt", b"XML:com.adobe.xmp\x00\x00\x00\x00\x00xmp")
    ztxt = _png_chunk(b"zTXt", b"Comment\x00\x00compressed")
    idat = _png_chunk(b"IDAT", b"pixel-data")
    iend = _png_chunk(b"IEND", b"")
    raw = sig + ihdr + exif + text_chunk + itxt + ztxt + idat + iend

    stripped = strip_image_metadata(raw, "image/png")

    assert stripped == sig + ihdr + idat + iend
    assert b"GPS-DATA" not in stripped
    assert b"Alice" not in stripped
    assert b"xmp" not in stripped
    assert b"compressed" not in stripped


def test_strip_webp_removes_exif_xmp_and_recalculates_riff_size_with_odd_padding():
    vp8 = _webp_chunk(b"VP8 ", b"abc")
    exif = _webp_chunk(b"EXIF", b"Exif-GPS-odd!")
    xmp = _webp_chunk(b"XMP ", b"<xmp>secret</xmp>")
    raw = _build_webp([vp8, exif, xmp])

    stripped = strip_image_metadata(raw, "image/webp")

    assert stripped == _build_webp([vp8])
    riff_size = struct.unpack("<I", stripped[4:8])[0]
    assert riff_size == len(stripped) - 8
    assert b"Exif-GPS-odd!" not in stripped
    assert b"secret" not in stripped
    assert b"VP8 " in stripped


async def test_read_validated_image_invokes_strip():
    app0 = _jpeg_segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
    app1 = _jpeg_segment(0xE1, b"Exif\x00\x00PRIVATE-GPS")
    sos_and_data = b"\xff\xda\x00\x08\x01\x01\x00\x00?\x00body\xff\xd9"
    raw = b"\xff\xd8" + app0 + app1 + sos_and_data

    result, content_type = await read_validated_image(_FakeUpload(raw, "image/jpeg"))

    assert content_type == "image/jpeg"
    assert b"PRIVATE-GPS" not in result
    assert result == b"\xff\xd8" + app0 + sos_and_data


def test_strip_handles_truncated_buffers_without_error():
    assert strip_image_metadata(b"\xff\xd8\xff\xe0short", "image/jpeg") == b"\xff\xd8\xff\xe0short"
    assert strip_image_metadata(b"\x89PNG\r\n\x1a\nshort", "image/png") == b"\x89PNG\r\n\x1a\nshort"
    assert strip_image_metadata(b"RIFF\x00\x00\x00\x00WEBPshort", "image/webp") == b"RIFF\x00\x00\x00\x00WEBPshort"
