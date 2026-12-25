from __future__ import annotations

import math
import sys
import types

import pytest

from isfitness.domain.ports.vision_pipeline import DetectedRegion, OcrLine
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


def test_rapidocr_engine_returns_empty_list_cleanly_without_library(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "rapidocr", None)
    monkeypatch.setitem(sys.modules, "rapidocr_onnxruntime", None)
    engine = RapidOcrEngine()
    assert engine.extract_lines(b"") == []
    assert engine.extract_lines(b"fake-bytes") == []


def test_rapidocr_engine_supports_v3_output_object(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeV3Result:
        txts = ("Energia (kcal/kJ)", "  ", "131/546")
        scores = (0.97, 0.50, 0.91)
        boxes = (
            [[10, 20], [110, 20], [110, 40], [10, 40]],
            [[0, 0], [5, 0], [5, 5], [0, 5]],
            [[10, 45], [80, 45], [80, 65], [10, 65]],
        )

    class FakeRapidOCR:
        def __call__(self, image: bytes) -> FakeV3Result:
            assert image == b"img-v3"
            return FakeV3Result()

    fake_module = types.ModuleType("rapidocr")
    fake_module.RapidOCR = FakeRapidOCR
    monkeypatch.setitem(sys.modules, "rapidocr", fake_module)
    monkeypatch.setitem(sys.modules, "rapidocr_onnxruntime", None)

    lines = RapidOcrEngine().extract_lines(b"img-v3")
    assert lines == [
        OcrLine(text="Energia (kcal/kJ)", confidence=0.97, bbox=(10, 20, 110, 40)),
        OcrLine(text="131/546", confidence=0.91, bbox=(10, 45, 80, 65)),
    ]


def test_rapidocr_engine_handles_v3_empty_txts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class EmptyV3Result:
        txts = None
        scores = None
        boxes = None

    class FakeRapidOCR:
        def __call__(self, image: bytes) -> EmptyV3Result:
            return EmptyV3Result()

    fake_module = types.ModuleType("rapidocr")
    fake_module.RapidOCR = FakeRapidOCR
    monkeypatch.setitem(sys.modules, "rapidocr", fake_module)

    assert RapidOcrEngine().extract_lines(b"img-empty") == []


def test_rapidocr_engine_falls_back_to_legacy_tuple_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class LegacyRapidOCR:
        def __call__(self, image: bytes):
            assert image == b"img-legacy"
            return (
                [
                    ([[1, 2], [51, 2], [51, 22], [1, 22]], "Sodio 65 mg", "0.88"),
                    ([[0, 0], [1, 0], [1, 1], [0, 1]], "   ", 0.2),
                ],
                [0.1],
            )

    legacy_module = types.ModuleType("rapidocr_onnxruntime")
    legacy_module.RapidOCR = LegacyRapidOCR
    monkeypatch.setitem(sys.modules, "rapidocr", None)
    monkeypatch.setitem(sys.modules, "rapidocr_onnxruntime", legacy_module)

    lines = RapidOcrEngine().extract_lines(b"img-legacy")
    assert lines == [
        OcrLine(text="Sodio 65 mg", confidence=0.88, bbox=(1, 2, 51, 22)),
    ]


def test_l2_normalize_returns_unit_norm_and_handles_zero_vector() -> None:
    vec = l2_normalize([3.0, 4.0])
    assert vec == pytest.approx((0.6, 0.8))
    assert math.sqrt(sum(v * v for v in vec)) == pytest.approx(1.0)
    assert l2_normalize([0.0, 0.0, 0.0]) == (0.0, 0.0, 0.0)


def test_siglip2_embedder_fallback_produces_deterministic_unit_768d_vector() -> None:
    embedder = SigLip2OnnxEmbedder(model_path="", dim=768)
    assert embedder.model_version == "fallback-hist-768-v1"
    assert embedder.is_semantic is False
    data = bytes(range(256)) * 4
    v1 = embedder.embed(data)
    v2 = embedder.embed(data)
    assert len(v1) == 768
    assert v1 == v2
    assert math.sqrt(sum(x * x for x in v1)) == pytest.approx(1.0)
    assert embedder.embed(b"") == tuple(0.0 for _ in range(768))


def test_siglip2_embedder_is_semantic_when_session_present() -> None:
    embedder = SigLip2OnnxEmbedder(model_path="", dim=768)
    embedder._load_attempted = True
    embedder._session = object()
    assert embedder.is_semantic is True
    assert embedder.model_version == "siglip2-base-p16-224-int8"
