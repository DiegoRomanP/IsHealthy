from __future__ import annotations

import asyncio
import inspect
import json
import time
from decimal import Decimal
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from isfitness.application.errors import ExtractionFailedError
from isfitness.application.use_cases.analyze_product_photo import AnalyzeProductPhoto
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.ports.extractor import ExtractedProductData
from isfitness.domain.ports.vision_pipeline import DetectedRegion, OcrLine
from isfitness.presentation.dependencies import (
    get_analyze_product_photo,
    get_token_user_id,
)
from isfitness.presentation.errors import register_exception_handlers
from isfitness.presentation.routers import analysis
from ocr_worker.pipeline import FreeOcrPipeline
from ocr_worker.sqs_handler import handle_sqs_batch, lambda_handler
from tests.fakes import (
    FakeAnalysisCache,
    FakeAnalysisJobQueue,
    FakeAnalysisJobRepository,
    FakeClock,
    FakeImageStorage,
    FakeIngredientRepository,
    FakeProductRepository,
)
from tests.table import make_table


class _CountingSlowExtractor:
    def __init__(self, delay_s: float = 0.0) -> None:
        self._delay_s = delay_s
        self.calls = 0

    async def extract(self, image: bytes, content_type: str) -> ExtractedProductData:
        self.calls += 1
        if self._delay_s > 0:
            await asyncio.sleep(self._delay_s)
        return ExtractedProductData(
            name="Producto Lento",
            brand="Marca",
            ingredients=("harina de trigo integral",),
            nutrition=NutritionPerServing(serving_size="40 g", calories_kcal=Decimal("150")),
        )


class _StubOffClient:
    def __init__(self, result: ExtractedProductData | None) -> None:
        self._result = result
        self.calls = 0

    async def fetch_by_barcode(self, barcode: str) -> ExtractedProductData | None:
        self.calls += 1
        return self._result


class _StubBarcodeReader:
    def read(self, image: bytes) -> str | None:
        return None


class _StubRegionDetector:
    def detect(self, image: bytes) -> list[DetectedRegion]:
        return [DetectedRegion(label="ingredients", bbox=(0, 0, 10, 10), confidence=0.95)]


class _SlowBlockingOcrEngine:
    def __init__(self, sleep_s: float = 0.12) -> None:
        self._sleep_s = sleep_s

    def extract_lines(self, image: bytes) -> list[OcrLine]:
        time.sleep(self._sleep_s)
        return [OcrLine(text="Avena Integral", confidence=0.92, bbox=(0, 0, 10, 10))]


class _StubEmbedder:
    model_version = "stub-v1"

    def embed(self, image: bytes) -> tuple[float, ...]:
        return (0.1, 0.2, 0.3)


class _FakeLambdaContext:
    function_name = "OcrFallbackFunction"
    aws_request_id = "req-123"


def _build_use_case(
    *,
    extractor: Any | None = None,
    off_client: Any | None = None,
    jobs: FakeAnalysisJobRepository | None = None,
    job_queue: FakeAnalysisJobQueue | None = None,
    cloud_timeout_s: float = 6.0,
) -> tuple[
    AnalyzeProductPhoto,
    _CountingSlowExtractor,
    FakeProductRepository,
    FakeImageStorage,
    FakeAnalysisCache,
]:
    ext = extractor or _CountingSlowExtractor()
    products = FakeProductRepository()
    storage = FakeImageStorage()
    cache = FakeAnalysisCache()
    uc = AnalyzeProductPhoto(
        extractor=ext,
        ingredients=FakeIngredientRepository(make_table()),
        products=products,
        storage=storage,
        analysis_cache=cache,
        clock=FakeClock(),
        off_client=off_client,
        jobs=jobs,
        job_queue=job_queue,
        cloud_timeout_s=cloud_timeout_s,
    )
    return uc, ext, products, storage, cache


async def test_ocr_text_fast_path_without_image_bytes():
    use_case, extractor, products, storage, _ = _build_use_case()
    ocr_text = (
        "Barrita de cereal Crunchy\n"
        "NutriBar\n"
        "Ingredientes: jarabe de maíz de alta fructosa, harina de trigo integral.\n"
        "Porción: 40 g\n"
        "Calorías: 180 kcal\n"
        "Azúcares: 8.2 g\n"
        "Azúcares añadidos: 6.0 g\n"
        "Sodio: 210 mg\n"
    )

    dto = await use_case.execute(ocr_text=ocr_text, actor_id="u1")

    assert dto.cached is False
    assert dto.recognition_source == "ocr_fast"
    assert dto.product.name == "Barrita de cereal Crunchy"
    assert dto.score < 60
    assert extractor.calls == 0
    assert storage.calls == 0
    persisted = await products.get(dto.product.id)
    assert persisted is not None


async def test_barcode_only_fast_path_without_image_bytes():
    off_data = ExtractedProductData(
        name="Yogur Natural",
        brand="Lactea",
        ingredients=("leche",),
        nutrition=NutritionPerServing(serving_size="125 g", calories_kcal=Decimal("80")),
        barcode="7791234567890",
        recognition_source="open_food_facts",
    )
    off_client = _StubOffClient(off_data)
    use_case, extractor, products, storage, _ = _build_use_case(off_client=off_client)

    dto = await use_case.execute(barcode="7791234567890", actor_id="u1")

    assert dto.product.name == "Yogur Natural"
    assert dto.barcode == "7791234567890"
    assert off_client.calls == 1
    assert extractor.calls == 0
    assert storage.calls == 0

    second = await use_case.execute(barcode="7791234567890", actor_id="u1")
    assert second.cached is True
    assert second.recognition_source == "barcode"
    assert second.product.id == dto.product.id
    assert off_client.calls == 1


async def test_barcode_only_missing_raises_extraction_failed():
    use_case, extractor, _, _, _ = _build_use_case(off_client=_StubOffClient(None))

    with pytest.raises(ExtractionFailedError):
        await use_case.execute(barcode="7790000000000", actor_id="u1")
    assert extractor.calls == 0


async def test_cloud_timeout_degrades_to_queued_job_and_enqueues_sqs():
    jobs = FakeAnalysisJobRepository()
    queue = FakeAnalysisJobQueue()
    slow_extractor = _CountingSlowExtractor(delay_s=0.5)
    use_case, _, _, storage, _ = _build_use_case(
        extractor=slow_extractor,
        jobs=jobs,
        job_queue=queue,
        cloud_timeout_s=0.05,
    )

    dto = await use_case.execute(
        image=b"fake-image-bytes",
        content_type="image/jpeg",
        barcode="7791234567890",
        actor_id="user-42",
    )

    assert dto.status == "queued"
    assert dto.job_id is not None
    assert dto.cached is False
    assert dto.recognition_source == "ocr_fast"
    assert dto.disclaimer == "Red lenta o procesamiento en curso. Te avisaremos al completar."
    assert storage.calls == 1

    persisted_job = await jobs.get(dto.job_id)
    assert persisted_job is not None
    assert persisted_job.status == "queued"
    assert persisted_job.user_id == "user-42"
    assert persisted_job.barcode == "7791234567890"

    assert len(queue.enqueued) == 1
    enqueued = queue.enqueued[0]
    assert enqueued.job_id == dto.job_id
    assert enqueued.user_id == "user-42"
    assert enqueued.image_id == persisted_job.image_id
    assert enqueued.barcode == "7791234567890"


async def test_cloud_timeout_without_queue_raises_extraction_failed():
    slow_extractor = _CountingSlowExtractor(delay_s=0.5)
    use_case, _, _, _, _ = _build_use_case(
        extractor=slow_extractor,
        cloud_timeout_s=0.05,
    )

    with pytest.raises(ExtractionFailedError):
        await use_case.execute(
            image=b"fake-image-bytes",
            content_type="image/jpeg",
            actor_id="user-42",
        )


async def test_router_accepts_ocr_text_without_image_and_returns_202():
    use_case, _, _, _, _ = _build_use_case()
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(analysis.router, prefix="/api/v1")
    app.dependency_overrides[get_token_user_id] = lambda: "u1"
    app.dependency_overrides[get_analyze_product_photo] = lambda: use_case

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.post(
            "/api/v1/analysis",
            data={"ocr_text": "Avena Crunch\nIngredientes: avena integral, miel"},
        )
        missing_resp = await client.post("/api/v1/analysis", data={})

    assert resp.status_code == 202
    body = resp.json()
    assert body["cached"] is False
    assert body["analysis"]["recognition_source"] == "ocr_fast"
    assert missing_resp.status_code == 400


async def test_free_ocr_pipeline_does_not_block_event_loop():
    pipeline = FreeOcrPipeline(
        barcode_reader=_StubBarcodeReader(),
        region_detector=_StubRegionDetector(),
        ocr_engine=_SlowBlockingOcrEngine(sleep_s=0.12),
        embedder=_StubEmbedder(),
        hasher=lambda _img: 42,
        preprocessor=lambda img, _bbox: img,
    )
    ticks = 0

    async def ticker() -> None:
        nonlocal ticks
        for _ in range(5):
            await asyncio.sleep(0.015)
            ticks += 1

    output, _ = await asyncio.gather(
        pipeline.process(b"img-bytes"),
        ticker(),
    )

    assert ticks == 5
    assert output.phash == 42
    assert len(output.ocr_lines) == 1
    assert output.ocr_lines[0].text == "Avena Integral"


def test_sqs_lambda_handler_signature_and_batch_item_failures():
    sig = inspect.signature(lambda_handler)
    params = list(sig.parameters.values())
    assert len(params) == 2

    bad_event = {
        "Records": [
            {"messageId": "msg-bad-json", "body": "{not-valid-json"},
            {"messageId": "msg-missing-fields", "body": json.dumps({"foo": "bar"})},
        ]
    }
    result = lambda_handler(bad_event, _FakeLambdaContext())
    assert result == {
        "batchItemFailures": [
            {"itemIdentifier": "msg-bad-json"},
            {"itemIdentifier": "msg-missing-fields"},
        ]
    }


def test_handle_sqs_batch_reports_only_failing_records():
    seen: list[str] = []

    async def processor(payload: dict[str, Any]) -> None:
        if payload.get("fail"):
            raise RuntimeError("boom")
        seen.append(str(payload["job_id"]))

    event = {
        "Records": [
            {"messageId": "m1", "body": json.dumps({"job_id": "j1"})},
            {"messageId": "m2", "body": json.dumps({"job_id": "j2", "fail": True})},
        ]
    }
    result = handle_sqs_batch(event, processor)
    assert seen == ["j1"]
    assert result == {"batchItemFailures": [{"itemIdentifier": "m2"}]}
