"""GeminiVisionClient: cliente persistente y reintentos acotados 429/503."""
from __future__ import annotations

import json

import httpx
import pytest

from isfitness.application.errors import ExtractionFailedError
from isfitness.infrastructure.vision.gemini_client import GeminiVisionClient

_OK_BODY = {
    "candidates": [
        {
            "content": {
                "parts": [
                    {
                        "text": json.dumps(
                            {
                                "name": "Barrita Crunchy",
                                "brand": "NutriBar",
                                "ingredients": ["azúcar"],
                                "nutrition": {"calories_kcal": 180},
                            }
                        )
                    }
                ]
            }
        }
    ]
}


def _client_with_handler(handler) -> GeminiVisionClient:
    client = GeminiVisionClient("api-key", retry_backoff_seconds=0)
    client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return client


async def test_reintenta_429_y_503_y_devuelve_resultado():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429)
        if calls == 2:
            return httpx.Response(503)
        return httpx.Response(200, json=_OK_BODY)

    client = _client_with_handler(handler)
    try:
        result = await client.extract(b"foto", "image/jpeg")
    finally:
        await client.aclose()

    assert calls == 3
    assert result.name == "Barrita Crunchy"
    assert result.brand == "NutriBar"


async def test_reintentos_acotados_y_error_422():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429)

    client = _client_with_handler(handler)
    try:
        with pytest.raises(ExtractionFailedError):
            await client.extract(b"foto", "image/jpeg")
    finally:
        await client.aclose()

    assert calls == 3  # intento inicial + 2 reintentos


async def test_aclose_cierra_pool_httpx_y_es_idempotente():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_OK_BODY)

    client = _client_with_handler(handler)
    http = client._http
    assert http is not None
    await client.aclose()
    assert http.is_closed
    await client.aclose()  # segunda llamada no falla


async def test_lifespan_de_main_cierra_el_extractor(monkeypatch):
    from isfitness import main

    closed: list[bool] = []

    class _Extractor:
        async def aclose(self) -> None:
            closed.append(True)

    monkeypatch.setattr(main, "get_extractor", lambda: _Extractor())
    async with main.app.router.lifespan_context(main.app):
        pass
    assert closed == [True]
