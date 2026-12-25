from __future__ import annotations

import base64
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx

from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.ports.extractor import ExtractedProductData
from ocr_worker.circuit_breaker import CircuitBreaker, CircuitOpenError

_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)
_PROMPT = (
    "Extract product label data strictly as JSON with keys: name, brand, ingredients "
    "(array of strings), front_claims (array of strings), barcode, category, nutrition "
    "(serving_size, calories_kcal, sugars_g, added_sugars_g, sodium_mg, saturated_fat_g, "
    "fiber_g, protein_g). Use null for missing fields."
)


def _to_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    raw = str(value).strip()
    if not raw:
        return None
    try:
        parsed = Decimal(raw)
    except InvalidOperation:
        return None
    if not parsed.is_finite():
        return None
    return parsed


def _to_str_tuple(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(str(item).strip() for item in value if str(item).strip())


def _parse_json_content(content: str) -> dict[str, Any]:
    cleaned = content.strip()
    match = _FENCE_RE.match(cleaned)
    if match:
        cleaned = match.group(1).strip()
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("VLM response JSON must be an object")
    return parsed


class FrontierVlmClient:
    def __init__(
        self,
        endpoint: str,
        model: str,
        api_key: str = "",
        timeout_seconds: float = 20.0,
        breaker: CircuitBreaker | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._endpoint = endpoint.rstrip("/")
        self._model = model
        self._api_key = api_key.strip()
        self._timeout_seconds = timeout_seconds
        self._breaker = breaker
        self._transport = transport

    async def extract(self, image: bytes, content_type: str) -> ExtractedProductData:
        if self._breaker is not None and not self._breaker.allow_request():
            raise CircuitOpenError("vlm circuit breaker is open")
        encoded = base64.b64encode(image).decode("ascii")
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload = {
            "model": self._model,
            "temperature": 0,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": _PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{content_type};base64,{encoded}"},
                        },
                    ],
                }
            ],
        }
        url = f"{self._endpoint}/v1/chat/completions"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise ValueError("VLM message content must be a string")
            parsed = _parse_json_content(content)
            extracted = self._to_extracted(parsed)
        except Exception:
            if self._breaker is not None:
                self._breaker.record_failure()
            raise
        if self._breaker is not None:
            self._breaker.record_success()
        return extracted

    def _to_extracted(self, data: dict[str, Any]) -> ExtractedProductData:
        raw_nutrition = data.get("nutrition")
        if not isinstance(raw_nutrition, dict):
            raw_nutrition = {}
        serving_raw = raw_nutrition.get("serving_size")
        brand_raw = data.get("brand")
        barcode_raw = data.get("barcode")
        category_raw = data.get("category")
        nutrition = NutritionPerServing(
            serving_size=str(serving_raw).strip() if serving_raw else None,
            calories_kcal=_to_decimal(raw_nutrition.get("calories_kcal")),
            sugars_g=_to_decimal(raw_nutrition.get("sugars_g")),
            added_sugars_g=_to_decimal(raw_nutrition.get("added_sugars_g")),
            sodium_mg=_to_decimal(raw_nutrition.get("sodium_mg")),
            saturated_fat_g=_to_decimal(raw_nutrition.get("saturated_fat_g")),
            fiber_g=_to_decimal(raw_nutrition.get("fiber_g")),
            protein_g=_to_decimal(raw_nutrition.get("protein_g")),
        )
        return ExtractedProductData(
            name=str(data.get("name") or "").strip(),
            brand=str(brand_raw).strip() if brand_raw else None,
            ingredients=_to_str_tuple(data.get("ingredients")),
            nutrition=nutrition,
            front_claims=_to_str_tuple(data.get("front_claims")),
            barcode=str(barcode_raw).strip() if barcode_raw else None,
            category=str(category_raw).strip() if category_raw else None,
            recognition_source="ocr_vlm",
        )
