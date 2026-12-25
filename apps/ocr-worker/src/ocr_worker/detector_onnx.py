from __future__ import annotations

from pathlib import Path
from typing import Any

from isfitness.domain.ports.vision_pipeline import DetectedRegion

LABEL_MAP: dict[int, str] = {
    0: "front_pack",
    1: "ingredients_block",
    2: "nutrition_table",
    3: "barcode",
}


def compute_iou(
    box_a: tuple[int, int, int, int],
    box_b: tuple[int, int, int, int],
) -> float:
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)
    inter_w = max(0, inter_x2 - inter_x1)
    inter_h = max(0, inter_y2 - inter_y1)
    inter_area = inter_w * inter_h
    if inter_area == 0:
        return 0.0
    area_a = max(0, ax2 - ax1) * max(0, ay2 - ay1)
    area_b = max(0, bx2 - bx1) * max(0, by2 - by1)
    union = area_a + area_b - inter_area
    if union <= 0:
        return 0.0
    return inter_area / union


def nms_boxes(
    regions: list[DetectedRegion],
    iou_threshold: float,
) -> list[DetectedRegion]:
    ordered = sorted(regions, key=lambda r: r.confidence, reverse=True)
    kept: list[DetectedRegion] = []
    for candidate in ordered:
        suppressed = any(
            existing.label == candidate.label
            and compute_iou(existing.bbox, candidate.bbox) > iou_threshold
            for existing in kept
        )
        if not suppressed:
            kept.append(candidate)
    return kept


class OnnxRegionDetector:
    def __init__(
        self,
        model_path: str = "",
        conf_threshold: float = 0.35,
        iou_threshold: float = 0.45,
        input_size: int = 640,
    ) -> None:
        self._model_path = model_path.strip()
        self._conf_threshold = conf_threshold
        self._iou_threshold = iou_threshold
        self._input_size = input_size
        self._session: Any = None
        self._load_attempted = False

    def _ensure_session(self) -> Any:
        if self._load_attempted:
            return self._session
        self._load_attempted = True
        if not self._model_path or not Path(self._model_path).is_file():
            return None
        try:
            import onnxruntime as ort
        except ImportError:
            return None
        try:
            self._session = ort.InferenceSession(
                self._model_path,
                providers=["CPUExecutionProvider"],
            )
        except Exception:
            self._session = None
        return self._session

    def detect(self, image: bytes) -> list[DetectedRegion]:
        if not image:
            return []
        session = self._ensure_session()
        if session is None:
            return [DetectedRegion(label="front_pack", bbox=(0, 0, 0, 0), confidence=1.0)]
        try:
            import cv2
            import numpy as np
        except ImportError:
            return [DetectedRegion(label="front_pack", bbox=(0, 0, 0, 0), confidence=1.0)]
        buf = np.frombuffer(image, dtype=np.uint8)
        mat = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if mat is None:
            return []
        orig_h, orig_w = mat.shape[:2]
        resized = cv2.resize(mat, (self._input_size, self._input_size))
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        chw = np.transpose(rgb, (2, 0, 1))[None, ...]
        input_name = session.get_inputs()[0].name
        outputs = session.run(None, {input_name: chw})
        scale_x = orig_w / float(self._input_size)
        scale_y = orig_h / float(self._input_size)
        regions = self._decode_outputs(outputs, scale_x, scale_y, orig_w, orig_h)
        if not regions:
            return [DetectedRegion(label="front_pack", bbox=(0, 0, orig_w, orig_h), confidence=1.0)]
        return nms_boxes(regions, self._iou_threshold)

    def _decode_outputs(
        self,
        outputs: list[Any],
        scale_x: float,
        scale_y: float,
        orig_w: int,
        orig_h: int,
    ) -> list[DetectedRegion]:
        if not outputs:
            return []
        primary = outputs[0]
        if len(getattr(primary, "shape", ())) == 3:
            primary = primary[0]
        if len(getattr(primary, "shape", ())) != 2:
            return []
        rows, cols = primary.shape
        if rows == 4 + len(LABEL_MAP) and cols > rows:
            primary = primary.T
            rows, cols = primary.shape
        candidates: list[DetectedRegion] = []
        if cols == 6:
            for row in primary:
                x1, y1, x2, y2, score, cls_id = (float(v) for v in row)
                if score < self._conf_threshold:
                    continue
                label = LABEL_MAP.get(int(cls_id))
                if label is None:
                    continue
                candidates.append(
                    DetectedRegion(
                        label=label,
                        bbox=(
                            max(0, min(orig_w, int(round(x1 * scale_x)))),
                            max(0, min(orig_h, int(round(y1 * scale_y)))),
                            max(0, min(orig_w, int(round(x2 * scale_x)))),
                            max(0, min(orig_h, int(round(y2 * scale_y)))),
                        ),
                        confidence=score,
                    )
                )
        elif cols >= 4 + len(LABEL_MAP):
            for row in primary:
                cx, cy, w, h = (float(v) for v in row[:4])
                scores = row[4 : 4 + len(LABEL_MAP)]
                cls_id = int(max(range(len(scores)), key=lambda idx: float(scores[idx])))
                score = float(scores[cls_id])
                if score < self._conf_threshold:
                    continue
                label = LABEL_MAP.get(cls_id)
                if label is None:
                    continue
                x1 = (cx - w * 0.5) * scale_x
                y1 = (cy - h * 0.5) * scale_y
                x2 = (cx + w * 0.5) * scale_x
                y2 = (cy + h * 0.5) * scale_y
                candidates.append(
                    DetectedRegion(
                        label=label,
                        bbox=(
                            max(0, min(orig_w, int(round(x1)))),
                            max(0, min(orig_h, int(round(y1)))),
                            max(0, min(orig_w, int(round(x2)))),
                            max(0, min(orig_h, int(round(y2)))),
                        ),
                        confidence=score,
                    )
                )
        return candidates
