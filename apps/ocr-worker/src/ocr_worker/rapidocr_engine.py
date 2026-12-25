from __future__ import annotations

from typing import Any

from isfitness.domain.ports.vision_pipeline import OcrLine


def _polygon_to_bbox(points: Any) -> tuple[int, int, int, int]:
    xs = [float(pt[0]) for pt in points]
    ys = [float(pt[1]) for pt in points]
    return (int(round(min(xs))), int(round(min(ys))), int(round(max(xs))), int(round(max(ys))))


class RapidOcrEngine:
    def __init__(self) -> None:
        self._engine: Any = None
        self._load_attempted = False

    def _ensure_engine(self) -> Any:
        if self._load_attempted:
            return self._engine
        self._load_attempted = True
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError:
            return None
        try:
            self._engine = RapidOCR()
        except Exception:
            self._engine = None
        return self._engine

    def extract_lines(self, image: bytes) -> list[OcrLine]:
        if not image:
            return []
        engine = self._ensure_engine()
        if engine is None:
            return []
        try:
            result, _ = engine(image)
        except Exception:
            return []
        if not result:
            return []
        lines: list[OcrLine] = []
        for entry in result:
            if len(entry) < 3:
                continue
            polygon, text, score = entry[0], entry[1], entry[2]
            cleaned = str(text).strip()
            if not cleaned:
                continue
            lines.append(
                OcrLine(
                    text=cleaned,
                    confidence=float(score),
                    bbox=_polygon_to_bbox(polygon),
                )
            )
        return lines
