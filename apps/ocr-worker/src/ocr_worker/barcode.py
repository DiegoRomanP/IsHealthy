from __future__ import annotations

import io

_VALID_BARCODE_LENGTHS = frozenset({8, 12, 13})


def validate_barcode(code: str) -> bool:
    digits = code.strip()
    if len(digits) not in _VALID_BARCODE_LENGTHS or not digits.isascii() or not digits.isdigit():
        return False
    total = sum(
        int(ch) * (3 if idx % 2 == 0 else 1)
        for idx, ch in enumerate(reversed(digits[:-1]))
    )
    expected = (10 - (total % 10)) % 10
    return expected == int(digits[-1])


class ZxingBarcodeReader:
    def read(self, image: bytes) -> str | None:
        if not image:
            return None
        try:
            import zxingcpp
            from PIL import Image
        except ImportError:
            return None
        try:
            with Image.open(io.BytesIO(image)) as opened:
                results = zxingcpp.read_barcodes(opened.convert("RGB"))
        except Exception:
            return None
        for result in results:
            candidate = str(getattr(result, "text", "")).strip()
            if validate_barcode(candidate):
                return candidate
        return None
