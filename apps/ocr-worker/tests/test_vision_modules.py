from __future__ import annotations

import math

import pytest

from isfitness.domain.ports.vision_pipeline import DetectedRegion
from ocr_worker.detector_onnx import OnnxRegionDetector, compute_iou, nms_boxes
from ocr_worker.preprocess import preprocess_for_ocr
from ocr_worker.rapidocr_engine import RapidOcrEngine
from ocr_worker.siglip2_embedder import SigLip2OnnxEmbedder, l2_normalize


def test_preprocess_for_ocr_passthrough_when_optional_libs_absent() -> None:
    raw = b"synthetic-image-payload"
    assert preprocess_for_ocr(raw) == raw
    assert preprocess_for_ocr(raw, crop_bbox=(0, 0, 10, 10)) == raw
    assert preprocess_for_ocr(b"") == b""


def test_compute_iou_handles_disjoint_identical_and_partial_overlap() -> None:
    assert compute_iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    assert compute_iou((0, 0, 10, 10), (0, 0, 10, 10)) == pytest.approx(1.0)
    assert compute_iou((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(50.0 / 150.0)
    assert compute_iou((5, 5, 5, 5), (0, 0, 10, 10)) == 0.0


def test_nms_boxes_suppresses_overlapping_same_label_and_keeps_distinct_labels() -> None:
    regions = [
        DetectedRegion(label="nutrition_table", bbox=(0, 0, 100, 100), confidence=0.95),
        DetectedRegion(label="nutrition_table", bbox=(5, 5, 100, 100), confidence=0.80),
        DetectedRegion(label="barcode", bbox=(0, 0, 100, 100), confidence=0.85),
        DetectedRegion(label="ingredients_block", bbox=(120, 0, 220, 100), confidence=0.70),
    ]
    kept = nms_boxes(regions, iou_threshold=0.45)
    assert len(kept) == 3
    assert kept[0].confidence == 0.95
    assert {r.label for r in kept} == {"nutrition_table", "barcode", "ingredients_block"}


def test_onnx_region_detector_returns_full_frame_fallback_when_unconfigured() -> None:
    detector = OnnxRegionDetector(model_path="")
    regions = detector.detect(b"image-bytes")
    assert regions == [DetectedRegion(label="front_pack", bbox=(0, 0, 0, 0), confidence=1.0)]
    assert detector.detect(b"") == []


def test_rapidocr_engine_returns_empty_list_cleanly_without_library() -> None:
    engine = RapidOcrEngine()
    assert engine.extract_lines(b"") == []
    assert engine.extract_lines(b"fake-bytes") == []


def test_l2_normalize_returns_unit_norm_and_handles_zero_vector() -> None:
    vec = l2_normalize([3.0, 4.0])
    assert vec == pytest.approx((0.6, 0.8))
    assert math.sqrt(sum(v * v for v in vec)) == pytest.approx(1.0)
    assert l2_normalize([0.0, 0.0, 0.0]) == (0.0, 0.0, 0.0)


def test_siglip2_embedder_fallback_produces_deterministic_unit_768d_vector() -> None:
    embedder = SigLip2OnnxEmbedder(model_path="", dim=768)
    assert embedder.model_version == "fallback-hist-768-v1"
    data = bytes(range(256)) * 4
    v1 = embedder.embed(data)
    v2 = embedder.embed(data)
    assert len(v1) == 768
    assert v1 == v2
    assert math.sqrt(sum(x * x for x in v1)) == pytest.approx(1.0)
    assert embedder.embed(b"") == tuple(0.0 for _ in range(768))
