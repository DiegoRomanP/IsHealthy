from __future__ import annotations

from decimal import Decimal

import httpx
import pytest

from ocr_worker.circuit_breaker import CircuitBreaker, CircuitOpenError
from ocr_worker.off_client import OpenFoodFactsHttpClient


async def test_off_client_parses_v2_payload_and_converts_per_100g_to_serving() -> None:
    captured: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["ua"] = request.headers.get("User-Agent", "")
        return httpx.Response(
            200,
            json={
                "status": 1,
                "product": {
                    "code": "7501055300075",
                    "product_name_es": "Avena Integral",
                    "brands": "Marca Uno, Marca Dos",
                    "ingredients_text_es": "Avena integral, sal marina, miel",
                    "serving_quantity": 40,
                    "serving_size": "40 g",
                    "categories_tags": ["en:breakfast-cereals", "es:avena"],
                    "nutriments": {
                        "energy-kcal_100g": 380,
                        "sugars_100g": 5.5,
                        "added-sugars_100g": 2.0,
                        "sodium_100g": 0.25,
                        "saturated-fat_100g": 1.2,
                        "fiber_100g": 10,
                        "proteins_100g": 13.5,
                    },
                },
            },
        )

    client = OpenFoodFactsHttpClient(transport=httpx.MockTransport(handler))
    result = await client.fetch_by_barcode("7501055300075")

    assert "/api/v2/product/7501055300075.json" in captured["url"]
    assert "fields=" in captured["url"]
    assert captured["ua"] == "IsFitNess/2.0"
    assert result is not None
    assert result.name == "Avena Integral"
    assert result.brand == "Marca Uno"
    assert result.ingredients == ("Avena integral", "sal marina", "miel")
    assert result.category == "breakfast-cereals"
    assert result.barcode == "7501055300075"
    assert result.recognition_source == "open_food_facts"
    assert result.nutrition.serving_size == "40 g"
    assert result.nutrition.calories_kcal == Decimal("152.00")
    assert result.nutrition.sugars_g == Decimal("2.20")
    assert result.nutrition.added_sugars_g == Decimal("0.80")
    assert result.nutrition.sodium_mg == Decimal("100.00")
    assert result.nutrition.saturated_fat_g == Decimal("0.48")
    assert result.nutrition.fiber_g == Decimal("4.00")
    assert result.nutrition.protein_g == Decimal("5.40")


async def test_off_client_rounds_half_up_and_handles_missing_serving_quantity() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "11100000" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "status": 1,
                    "product": {
                        "code": "11100000",
                        "product_name": "Bar",
                        "serving_quantity": "35",
                        "nutriments": {"sugars_100g": "1.01"},
                    },
                },
            )
        return httpx.Response(
            200,
            json={
                "status": 1,
                "product": {
                    "code": "22200000",
                    "product_name": "No Serving",
                    "nutriments": {"energy-kcal_100g": 400},
                },
            },
        )

    client = OpenFoodFactsHttpClient(transport=httpx.MockTransport(handler))
    r1 = await client.fetch_by_barcode("11100000")
    r2 = await client.fetch_by_barcode("22200000")

    assert r1 is not None
    assert r1.nutrition.sugars_g == Decimal("0.35")
    assert r2 is not None
    assert r2.nutrition.calories_kcal is None


@pytest.mark.parametrize(
    "invalid_code",
    ["", "   ", "123", "1234567", "123456789012345", "abc12345", "../75010553"],
)
async def test_off_client_rejects_invalid_barcode_without_http_call(
    invalid_code: str,
) -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500)

    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout_seconds=30.0)
    client = OpenFoodFactsHttpClient(
        breaker=breaker,
        transport=httpx.MockTransport(handler),
    )

    assert await client.fetch_by_barcode(invalid_code) is None
    assert calls == 0
    assert breaker.state == "closed"


async def test_off_client_returns_none_on_404_and_status_zero() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "404" in str(request.url):
            return httpx.Response(404)
        return httpx.Response(200, json={"status": 0})

    breaker = CircuitBreaker(failure_threshold=1, recovery_timeout_seconds=30.0)
    client = OpenFoodFactsHttpClient(
        breaker=breaker,
        transport=httpx.MockTransport(handler),
    )

    assert await client.fetch_by_barcode("40400000") is None
    assert await client.fetch_by_barcode("00000000") is None
    assert breaker.state == "closed"


async def test_off_client_trips_circuit_breaker_on_5xx_and_blocks_calls() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503)

    breaker = CircuitBreaker(failure_threshold=2, recovery_timeout_seconds=60.0)
    client = OpenFoodFactsHttpClient(
        breaker=breaker,
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(httpx.HTTPStatusError):
        await client.fetch_by_barcode("7501055300075")
    with pytest.raises(httpx.HTTPStatusError):
        await client.fetch_by_barcode("7501055300075")

    assert breaker.state == "open"
    with pytest.raises(CircuitOpenError):
        await client.fetch_by_barcode("7501055300075")
    assert calls == 2
