from __future__ import annotations

import io

_UINT64_MASK = (1 << 64) - 1
_INT64_SIGN_BIT = 1 << 63
_GRID_WIDTH = 9
_GRID_HEIGHT = 8
_GRID_SIZE = _GRID_WIDTH * _GRID_HEIGHT


def _to_signed_int64(value: int) -> int:
    masked = value & _UINT64_MASK
    if masked >= _INT64_SIGN_BIT:
        return masked - (1 << 64)
    return masked


def _dhash_from_grid(grid: list[float]) -> int:
    bits = 0
    for row in range(_GRID_HEIGHT):
        row_offset = row * _GRID_WIDTH
        for col in range(_GRID_HEIGHT):
            bits = (bits << 1) | int(grid[row_offset + col] > grid[row_offset + col + 1])
    return _to_signed_int64(bits)


def _byte_grid(image: bytes) -> list[float]:
    length = len(image)
    if length == 0:
        return []
    grid: list[float] = []
    for index in range(_GRID_SIZE):
        start = (index * length) // _GRID_SIZE
        end = ((index + 1) * length) // _GRID_SIZE
        if end <= start:
            end = min(start + 1, length)
            if start >= length:
                start = length - 1
                end = length
        window = image[start:end]
        grid.append(sum(window) / len(window))
    return grid


def _pil_grid(image: bytes) -> list[float] | None:
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(image)) as opened:
            resample = getattr(Image, "Resampling", Image).LANCZOS
            gray = opened.convert("L").resize((_GRID_WIDTH, _GRID_HEIGHT), resample)
            return [float(px) for px in gray.getdata()]
    except Exception:
        return None


def compute_phash(image: bytes) -> int:
    if not image:
        return 0
    grid = _pil_grid(image)
    if grid is None:
        grid = _byte_grid(image)
    return _dhash_from_grid(grid)


def hamming_distance(a: int, b: int) -> int:
    return ((a & _UINT64_MASK) ^ (b & _UINT64_MASK)).bit_count()
