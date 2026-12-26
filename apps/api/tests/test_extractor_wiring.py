from __future__ import annotations

import builtins
import sys
import types

import pytest

from isfitness.application.errors import ExtractionFailedError
from isfitness.infrastructure.config import get_settings
from isfitness.infrastructure.vision.fake_extractor import FakeGeminiExtractor
from isfitness.infrastructure.vision.free_ocr_adapter import FreeOcrProductExtractor
from isfitness.infrastructure.vision.gemini_client import GeminiVisionClient
from isfitness.presentation.dependencies import _get_extractor_singleton


@pytest.fixture(autouse=True)
def _clear_extractor_caches():
    _get_extractor_singleton.cache_clear()
    get_settings.cache_clear()
    yield
    _get_extractor_singleton.cache_clear()
    get_settings.cache_clear()


def test_get_extractor_singleton_returns_fake_when_ocr_mode_fake(monkeypatch):
    monkeypatch.setenv("OCR_MODE", "fake")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("OCR_VLM_ENDPOINT", "http://vlm.local")

    extractor = _get_extractor_singleton()

    assert isinstance(extractor, FakeGeminiExtractor)


def test_get_extractor_singleton_prefers_gemini_when_api_key_set(monkeypatch):
    monkeypatch.setenv("OCR_MODE", "free")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("OCR_VLM_ENDPOINT", "")

    extractor = _get_extractor_singleton()

    assert isinstance(extractor, GeminiVisionClient)


def test_get_extractor_singleton_returns_free_ocr_without_vlm_endpoint(monkeypatch):
    monkeypatch.setenv("OCR_MODE", "free")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("OCR_VLM_ENDPOINT", "")

    extractor = _get_extractor_singleton()

    assert isinstance(extractor, FreeOcrProductExtractor)


async def test_free_ocr_extract_raises_when_ocr_worker_missing(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "ocr_worker" or name.startswith("ocr_worker."):
            raise ModuleNotFoundError("No module named 'ocr_worker'")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    extractor = FreeOcrProductExtractor()

    with pytest.raises(ExtractionFailedError) as exc_info:
        await extractor.extract(b"fake-image", "image/jpeg")

    message = str(exc_info.value)
    assert "uv sync --extra ocr" in message
    assert "GEMINI_API_KEY" in message
    assert "OCR_MODE=fake" in message


async def test_free_ocr_extract_raises_when_rapidocr_unavailable_without_vlm(monkeypatch):
    fake_barcode = types.ModuleType("ocr_worker.barcode")
    fake_barcode.ZxingBarcodeReader = lambda: object()

    fake_cb = types.ModuleType("ocr_worker.circuit_breaker")
    fake_cb.CircuitBreaker = lambda: object()

    fake_detector = types.ModuleType("ocr_worker.detector_onnx")
    fake_detector.OnnxRegionDetector = lambda path: object()

    fake_pipeline = types.ModuleType("ocr_worker.pipeline")
    fake_pipeline.FreeOcrPipeline = lambda **kwargs: object()

    class _UnavailableRapidOcrEngine:
        def _ensure_engine(self):
            return None

    fake_rapidocr = types.ModuleType("ocr_worker.rapidocr_engine")
    fake_rapidocr.RapidOcrEngine = _UnavailableRapidOcrEngine

    fake_embedder = types.ModuleType("ocr_worker.siglip2_embedder")
    fake_embedder.SigLip2OnnxEmbedder = lambda path: object()

    fake_vlm = types.ModuleType("ocr_worker.vlm_fallback")
    fake_vlm.FrontierVlmClient = lambda **kwargs: object()

    fake_root = types.ModuleType("ocr_worker")

    for module_name, module in {
        "ocr_worker": fake_root,
        "ocr_worker.barcode": fake_barcode,
        "ocr_worker.circuit_breaker": fake_cb,
        "ocr_worker.detector_onnx": fake_detector,
        "ocr_worker.pipeline": fake_pipeline,
        "ocr_worker.rapidocr_engine": fake_rapidocr,
        "ocr_worker.siglip2_embedder": fake_embedder,
        "ocr_worker.vlm_fallback": fake_vlm,
    }.items():
        monkeypatch.setitem(sys.modules, module_name, module)

    extractor = FreeOcrProductExtractor(vlm_endpoint="")

    with pytest.raises(ExtractionFailedError) as exc_info:
        await extractor.extract(b"fake-image", "image/jpeg")

    message = str(exc_info.value)
    assert "RapidOCR" in message
    assert "uv sync --extra ocr" in message
    assert "GEMINI_API_KEY" in message
    assert "OCR_MODE=fake" in message
