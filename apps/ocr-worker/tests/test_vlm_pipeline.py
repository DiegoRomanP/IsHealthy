from __future__ import annotations

import json
from decimal import Decimal

import httpx
import pytest

from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.ports.extractor import ExtractedProductData
from isfitness.domain.ports.vision_pipeline import DetectedRegion, OcrLine
from ocr_worker.circuit_breaker import CircuitBreaker, CircuitOpenError
from ocr_worker.pipeline import FreeOcrPipeline
from ocr_worker.vlm_fallback import FrontierVlmClient


class StubBarcodeReader:
    def __init__(self, barcode: str | None) -> None:
        self._barcode = barcode

    def read(self, image: bytes) -> str | None:
        return self._barcode


class StubDetector:
    def __init__(self, regions: list[DetectedRegion]) -> None:
        self._regions = regions

    def detect(self, image: bytes) -> list[DetectedRegion]:
        return list(self._regions)


class StubOcrEngine:
    def __init__(self, lines: list[OcrLine]) -> None:
        self._lines = lines

    def extract_lines(self, image: bytes) -> list[OcrLine]:
        return list(self._lines)


class StubEmbedder:
    @property
    def model_version(self) -> str:
        return "stub-768"

    def embed(self, image: bytes) -> tuple[float, ...]:
        return (1.0, 0.0)


async def test_vlm_client_parses_strict_json_and_fenced_json() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        content = (
            "```json\n"
            + json.dumps(
                {
                    "name": "Yogurt Griego",
                    "brand": "Lala",
                    "ingredients": ["Leche descremada", "Cultivos lácteos"],
                    "front_claims": ["Sin azúcar añadida"],
                    "barcode": "7501055300075",
                    "category": "yogurt",
                    "nutrition": {
                        "serving_size": "150 g",
                        "calories_kcal": 110,
                        "sugars_g": 4.5,
                        "added_sugars_g": 0,
                        "sodium_mg": 65,
                        "saturated_fat_g": 0.5,
                        "fiber_g": 0,
                        "protein_g": 15,
                    },
                }
            )
            + "\n```"
        )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}}]},
        )

    client = FrontierVlmClient(
        endpoint="http://vlm.local:8000",
        model="paddleocr-vl",
        api_key="secret-token",
        transport=httpx.MockTransport(handler),
    )
    result = await client.extract(b"img-bytes", "image/jpeg")

    assert captured["auth"] == "Bearer secret-token"
    assert isinstance(captured["body"], dict)
    assert captured["body"]["model"] == "paddleocr-vl"
    assert result.name == "Yogurt Griego"
    assert result.brand == "Lala"
    assert result.ingredients == ("Leche descremada", "Cultivos lácteos")
    assert result.front_claims == ("Sin azúcar añadida",)
    assert result.barcode == "7501055300075"
    assert result.category == "yogurt"
    assert result.recognition_source == "ocr_vlm"
    assert result.nutrition.protein_g == Decimal("15")
    assert result.nutrition.calories_kcal == Decimal("110")
    assert result.nutrition.sugars_g == Decimal("4.5")


async def test_vlm_client_trips_circuit_breaker_on_failure() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout_seconds=60.0)
    client = FrontierVlmClient(
        endpoint="http://vlm.local:8000",
        model="paddleocr-vl",
        breaker=breaker,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(httpx.HTTPStatusError):
        await client.extract(b"img", "image/jpeg")
    assert breaker.state == "open"
    with pytest.raises(CircuitOpenError):
        await client.extract(b"img", "image/jpeg")


async def test_vlm_client_rejects_invalid_json_and_records_failure() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "not json at all"}}]},
        )

    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout_seconds=60.0)
    client = FrontierVlmClient(
        endpoint="http://vlm.local:8000",
        model="paddleocr-vl",
        breaker=breaker,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ValueError):
        await client.extract(b"img", "image/jpeg")
    assert breaker.state == "open"


async def test_pipeline_fast_path_skips_vlm_when_confidence_meets_threshold() -> None:
    def vlm_handler(_: httpx.Request) -> httpx.Response:
        raise AssertionError("VLM should not be called on high-confidence OCR")

    vlm = FrontierVlmClient(
        endpoint="http://vlm.local:8000",
        model="paddleocr-vl",
        transport=httpx.MockTransport(vlm_handler),
    )
    pipeline = FreeOcrPipeline(
        barcode_reader=StubBarcodeReader("7501055300075"),
        region_detector=StubDetector(
            [DetectedRegion(label="nutrition_table", bbox=(0, 0, 0, 0), confidence=0.95)]
        ),
        ocr_engine=StubOcrEngine(
            [
                OcrLine(text="Granola", confidence=0.90, bbox=(0, 0, 50, 20)),
                OcrLine(text="Proteina 10g", confidence=0.80, bbox=(0, 25, 80, 45)),
            ]
        ),
        embedder=StubEmbedder(),
        vlm_client=vlm,
        ocr_confidence_threshold=0.75,
        ocr_line_parser=lambda lines: ExtractedProductData(
            name=lines[0].text,
            brand=None,
            ingredients=("avena",),
            nutrition=NutritionPerServing(protein_g=Decimal("10")),
            ocr_confidence=0.85,
            recognition_source="ocr_fast",
        ),
    )

    output = await pipeline.process(b"sample-image")
    assert output.barcode == "7501055300075"
    assert output.provider_used == "ocr_fast"
    assert output.mean_confidence == pytest.approx(0.85)
    assert output.model_version == "stub-768"
    assert output.embedding == (1.0, 0.0)
    assert output.extracted is not None
    assert output.extracted.name == "Granola"


async def test_pipeline_escalates_to_vlm_when_ocr_confidence_is_low() -> None:
    def vlm_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "name": "Barra Proteica",
                                    "brand": "Fit",
                                    "ingredients": ["Suero", "Cacao"],
                                    "nutrition": {"protein_g": 20},
                                }
                            )
                        }
                    }
                ]
            },
        )

    vlm = FrontierVlmClient(
        endpoint="http://vlm.local:8000",
        model="paddleocr-vl",
        transport=httpx.MockTransport(vlm_handler),
    )
    pipeline = FreeOcrPipeline(
        barcode_reader=StubBarcodeReader(None),
        region_detector=StubDetector(
            [DetectedRegion(label="front_pack", bbox=(0, 0, 0, 0), confidence=1.0)]
        ),
        ocr_engine=StubOcrEngine(
            [OcrLine(text="blurry", confidence=0.40, bbox=(0, 0, 20, 10))]
        ),
        embedder=StubEmbedder(),
        vlm_client=vlm,
        ocr_confidence_threshold=0.75,
    )

    output = await pipeline.process(b"blurry-image")
    assert output.provider_used == "ocr_vlm"
    assert output.mean_confidence == pytest.approx(0.40)
    assert output.extracted is not None
    assert output.extracted.name == "Barra Proteica"
    assert output.extracted.recognition_source == "ocr_vlm"
    assert output.extracted.nutrition.protein_g == Decimal("20")


async def test_pipeline_falls_back_to_ocr_lines_when_vlm_circuit_is_open() -> None:
    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout_seconds=60.0)
    breaker.record_failure()
    vlm = FrontierVlmClient(
        endpoint="http://vlm.local:8000",
        model="paddleocr-vl",
        breaker=breaker,
        transport=httpx.MockTransport(lambda _: httpx.Response(500)),
    )
    pipeline = FreeOcrPipeline(
        barcode_reader=StubBarcodeReader(None),
        region_detector=StubDetector(
            [DetectedRegion(label="front_pack", bbox=(0, 0, 0, 0), confidence=1.0)]
        ),
        ocr_engine=StubOcrEngine(
            [OcrLine(text="Leche Almendra", confidence=0.50, bbox=(0, 0, 40, 20))]
        ),
        embedder=StubEmbedder(),
        vlm_client=vlm,
        ocr_confidence_threshold=0.75,
    )

    output = await pipeline.process(b"img")
    assert output.provider_used == "ocr_fast"
    assert output.extracted is not None
    assert output.extracted.name == "Leche Almendra"
