from __future__ import annotations

from typing import Any

from isfitness.domain.ports.vision_pipeline import OcrLine


def _polygon_to_bbox(points: Any) -> tuple[int, int, int, int]:
    xs = [float(pt[0]) for pt in points]
    ys = [float(pt[1]) for pt in points]
    return (int(round(min(xs))), int(round(min(ys))), int(round(max(xs))), int(round(max(ys))))


def _parse_v3_output(raw: Any) -> list[OcrLine]:
    txts = getattr(raw, "txts", None)
    if txts is None or len(txts) == 0:
        return []
    scores = getattr(raw, "scores", None)
    boxes = getattr(raw, "boxes", None)
    lines: list[OcrLine] = []
    for idx, text in enumerate(txts):
        cleaned = str(text).strip()
        if not cleaned:
            continue
        score = float(scores[idx]) if scores is not None and idx < len(scores) else 0.0
        bbox = (
            _polygon_to_bbox(boxes[idx])
            if boxes is not None and idx < len(boxes)
            else (0, 0, 0, 0)
        )
        lines.append(OcrLine(text=cleaned, confidence=score, bbox=bbox))
    return lines


def _parse_legacy_output(raw: Any) -> list[OcrLine]:
    result = raw[0] if isinstance(raw, tuple) else raw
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


class RapidOcrEngine:
    def __init__(self) -> None:
        self._engine: Any = None
        self._load_attempted = False

    def _ensure_engine(self) -> Any:
        if self._load_attempted:
            return self._engine
        self._load_attempted = True
        rapid_ocr_cls: Any = None
        try:
            from rapidocr import RapidOCR as rapid_ocr_cls
        except ImportError:
            try:
                from rapidocr_onnxruntime import RapidOCR as rapid_ocr_cls
            except ImportError:
                return None
        try:
            self._engine = rapid_ocr_cls()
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
            raw = engine(image)
        except Exception:
            return []
        if hasattr(raw, "txts") and hasattr(raw, "scores") and hasattr(raw, "boxes"):
            return _parse_v3_output(raw)
        return _parse_legacy_output(raw)
