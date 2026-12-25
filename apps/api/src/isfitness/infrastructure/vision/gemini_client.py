"""GeminiVisionClient — extractor real con Gemini Vision (.docs/backend/api.md §9).

La IA SOLO extrae datos del envase (nombre, marca, ingredientes, tabla
nutricional por porción); el scoring es local y determinista. JSON mode
explícito y temperature 0 para minimizar varianza de extracción.
"""
from __future__ import annotations

import asyncio
import base64
import json
from decimal import Decimal, InvalidOperation

import httpx

from isfitness.application.errors import ExtractionFailedError
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.ports.extractor import ExtractedProductData

_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

_PROMPT = """\
Eres un extractor de datos de envases alimentarios. Analiza la foto y devuelve \
EXCLUSIVAMENTE un objeto JSON válido con esta estructura exacta:
{"name": "...", "brand": "...", "ingredients": ["..."], "nutrition": \
{"serving_size": "...", "calories_kcal": n, "sugars_g": n, "added_sugars_g": n, \
"sodium_mg": n, "saturated_fat_g": n, "fiber_g": n, "protein_g": n}}
Reglas:
- nutrition SIEMPRE por porción; si el envase solo declara por 100 g, \
convierte a porción usando el tamaño de porción declarado.
- added_sugars_g: null si el envase no distingue azúcares añadidos.
- Usa null en cualquier valor no declarado; usa 0 solo si es 0 real.
- ingredients: la lista tal como aparece en el envase, en orden.
- name/brand: texto visible del envase; brand null si no aparece.
- Si la foto no muestra un envase de producto alimentario legible, \
devuelve exactamente {"error": "not_a_food_label"}."""


def _dec(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _parse_response(payload: dict) -> ExtractedProductData:
    try:
        text = payload["candidates"][0]["content"]["parts"][0]["text"]
        data = json.loads(text)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise ExtractionFailedError(
            "La imagen no pudo ser analizada como envase de producto."
        ) from exc
    if not isinstance(data, dict) or data.get("error"):
        raise ExtractionFailedError(
            "La imagen no corresponde a un envase de producto legible."
        )
    name = (data.get("name") or "").strip()
    if not name:
        raise ExtractionFailedError(
            "La imagen no corresponde a un envase de producto legible."
        )
    raw_nutrition = data.get("nutrition") or {}
    nutrition = NutritionPerServing(
        serving_size=raw_nutrition.get("serving_size"),
        calories_kcal=_dec(raw_nutrition.get("calories_kcal")),
        sugars_g=_dec(raw_nutrition.get("sugars_g")),
        added_sugars_g=_dec(raw_nutrition.get("added_sugars_g")),
        sodium_mg=_dec(raw_nutrition.get("sodium_mg")),
        saturated_fat_g=_dec(raw_nutrition.get("saturated_fat_g")),
        fiber_g=_dec(raw_nutrition.get("fiber_g")),
        protein_g=_dec(raw_nutrition.get("protein_g")),
    )
    return ExtractedProductData(
        name=name,
        brand=(data.get("brand") or None),
        ingredients=tuple(
            str(i).strip() for i in (data.get("ingredients") or []) if str(i).strip()
        ),
        nutrition=nutrition,
    )


_RETRYABLE_STATUS_CODES = frozenset({429, 503})
_MAX_RETRIES = 2


class GeminiVisionClient:
    """Adaptador ProductExtractor contra la API de Gemini."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        *,
        timeout_seconds: float = 30.0,
        retry_backoff_seconds: float = 0.5,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._retry_backoff_seconds = retry_backoff_seconds
        self._http: httpx.AsyncClient | None = None

    def _http_client(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient(timeout=self._timeout_seconds)
        return self._http

    async def aclose(self) -> None:
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    async def extract(self, image: bytes, content_type: str) -> ExtractedProductData:
        encoded = base64.b64encode(image).decode("ascii")
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"inline_data": {"mime_type": content_type, "data": encoded}},
                        {"text": _PROMPT},
                    ],
                }
            ],
            "generationConfig": {
                "response_mime_type": "application/json",
                "temperature": 0,
            },
        }
        url = _API_URL.format(model=self._model)
        client = self._http_client()
        response: httpx.Response | None = None
        for attempt in range(_MAX_RETRIES + 1):
            try:
                response = await client.post(
                    url, json=payload, headers={"x-goog-api-key": self._api_key}
                )
            except httpx.HTTPError as exc:
                raise ExtractionFailedError(
                    "No se pudo contactar al servicio de análisis de imagen."
                ) from exc
            if response.status_code == 200:
                return _parse_response(response.json())
            if (
                response.status_code not in _RETRYABLE_STATUS_CODES
                or attempt == _MAX_RETRIES
            ):
                break
            await asyncio.sleep(self._retry_backoff_seconds * (2**attempt))
        raise ExtractionFailedError(
            "No se pudo analizar la imagen con el servicio de visión."
        )
