from __future__ import annotations

import pytest

from ocr_worker.barcode import ZxingBarcodeReader, validate_barcode
from ocr_worker.phash import compute_phash, hamming_distance


def test_compute_phash_returns_signed_64bit_int_in_postgres_bigint_range() -> None:
    data = bytes(range(256))
    digest = compute_phash(data)
    assert isinstance(digest, int)
    assert -(1 << 63) <= digest <= (1 << 63) - 1


def test_compute_phash_is_deterministic_and_sensitive_to_input() -> None:
    a = bytes((i * 7) % 256 for i in range(512))
    b = bytes((255 - (i * 7) % 256) for i in range(512))
    assert compute_phash(a) == compute_phash(a)
    assert hamming_distance(compute_phash(a), compute_phash(a)) == 0
    assert hamming_distance(compute_phash(a), compute_phash(b)) > 0


def test_compute_phash_handles_empty_and_short_bytes() -> None:
    assert compute_phash(b"") == 0
    short_hash = compute_phash(b"\x00\xff\x10")
    assert -(1 << 63) <= short_hash <= (1 << 63) - 1


def test_hamming_distance_handles_signed_values_correctly() -> None:
    assert hamming_distance(-1, 0) == 64
    assert hamming_distance(-(1 << 63), (1 << 63) - 1) == 64
    assert hamming_distance(0b1010, 0b1100) == 2


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("4006381333931", True),
        ("4006381333932", False),
        ("96385074", True),
        ("96385075", False),
        ("036000291452", True),
        ("036000291453", False),
        ("7501055300075", True),
        ("12345", False),
        ("400638133393A", False),
        ("", False),
    ],
)
def test_validate_barcode_check_digits(code: str, expected: bool) -> None:
    assert validate_barcode(code) is expected


def test_zxing_barcode_reader_returns_none_cleanly_for_unreadable_or_empty() -> None:
    reader = ZxingBarcodeReader()
    assert reader.read(b"") is None
    assert reader.read(b"not-an-image") is None
