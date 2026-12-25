from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import httpx

from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.ports.extractor import ExtractedProductData
from ocr_worker.circuit_breaker import CircuitBreaker, CircuitOpenError

_OFF_FIELDS = (
    "code,product_name,product_name_es,brands,ingredients_text,"
    "ingredients_text_es,serving_quantity,serving_size,nutriments,categories_tags"
)
_USER_AGENT = "IsFitNess/2.0"
_TWO_DECIMALS = Decimal("0.01")
_HUNDRED = Decimal("100")
_THOUSAND = Decimal("1000")
_BARCODE_RE = re.compile(r"[0-9]{8,14}")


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


def _scale_per_serving(
    nutriments: dict[str, Any],
    key: str,
    serving_quantity: Decimal | None,
    multiplier: Decimal = Decimal("1"),
) -> Decimal | None:
    if serving_quantity is None or serving_quantity <= 0:
        return None
    base = _to_decimal(nutriments.get(key))
    if base is None:
        return None
    scaled = (base * multiplier * serving_quantity) / _HUNDRED
    return scaled.quantize(_TWO_DECIMALS, rounding=ROUND_HALF_UP)


def _parse_ingredients(product: dict[str, Any]) -> tuple[str, ...]:
    raw = product.get("ingredients_text_es") or product.get("ingredients_text") or ""
    if not isinstance(raw, str):
        return ()
    return tuple(item.strip() for item in raw.split(",") if item.strip())


def _parse_brand(product: dict[str, Any]) -> str | None:
    raw = product.get("brands")
    if not isinstance(raw, str):
        return None
    for part in raw.split(","):
        cleaned = part.strip()
        if cleaned:
            return cleaned
    return None


def _parse_category(product: dict[str, Any]) -> str | None:
    tags = product.get("categories_tags")
    if not isinstance(tags, list) or not tags:
        return None
    first = str(tags[0]).strip()
    if not first:
        return None
    if ":" in first:
        _, _, slug = first.partition(":")
        return slug or first
    return first


class OpenFoodFactsHttpClient:
    def __init__(
        self,
        base_url: str = "https://world.openfoodfacts.org",
        timeout_seconds: float = 3.0,
        breaker: CircuitBreaker | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._breaker = breaker
        self._transport = transport

    async def fetch_by_barcode(self, barcode: str) -> ExtractedProductData | None:
        code = barcode.strip()
        if not code or _BARCODE_RE.fullmatch(code) is None:
            return None
        if self._breaker is not None and not self._breaker.allow_request():
            raise CircuitOpenError("open_food_facts circuit breaker is open")
        url = f"{self._base_url}/api/v2/product/{code}.json"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.get(
                    url,
                    params={"fields": _OFF_FIELDS},
                    headers={"User-Agent": _USER_AGENT},
                )
        except httpx.HTTPError:
            if self._breaker is not None:
                self._breaker.record_failure()
            raise
        if response.status_code == 404:
            if self._breaker is not None:
                self._breaker.record_success()
            return None
        if response.status_code >= 500:
            if self._breaker is not None:
                self._breaker.record_failure()
            response.raise_for_status()
        try:
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            if self._breaker is not None:
                self._breaker.record_failure()
            raise
        if self._breaker is not None:
            self._breaker.record_success()
        if not isinstance(payload, dict) or payload.get("status") == 0:
            return None
        product = payload.get("product")
        if not isinstance(product, dict):
            return None
        return self._to_extracted(product, code)

    def _to_extracted(
        self,
        product: dict[str, Any],
        fallback_code: str,
    ) -> ExtractedProductData:
        nutriments = product.get("nutriments")
        if not isinstance(nutriments, dict):
            nutriments = {}
        serving_quantity = _to_decimal(product.get("serving_quantity"))
        serving_size_raw = product.get("serving_size")
        serving_size = str(serving_size_raw).strip() if serving_size_raw else None
        if not serving_size and serving_quantity is not None and serving_quantity > 0:
            serving_size = f"{serving_quantity} g"
        nutrition = NutritionPerServing(
            serving_size=serving_size,
            calories_kcal=_scale_per_serving(nutriments, "energy-kcal_100g", serving_quantity),
            sugars_g=_scale_per_serving(nutriments, "sugars_100g", serving_quantity),
            added_sugars_g=_scale_per_serving(nutriments, "added-sugars_100g", serving_quantity),
            sodium_mg=_scale_per_serving(
                nutriments,
                "sodium_100g",
                serving_quantity,
                multiplier=_THOUSAND,
            ),
            saturated_fat_g=_scale_per_serving(nutriments, "saturated-fat_100g", serving_quantity),
            fiber_g=_scale_per_serving(nutriments, "fiber_100g", serving_quantity),
            protein_g=_scale_per_serving(nutriments, "proteins_100g", serving_quantity),
        )
        name = str(
            product.get("product_name_es") or product.get("product_name") or ""
        ).strip()
        code = str(product.get("code") or fallback_code).strip()
        return ExtractedProductData(
            name=name,
            brand=_parse_brand(product),
            ingredients=_parse_ingredients(product),
            nutrition=nutrition,
            barcode=code or None,
            category=_parse_category(product),
            recognition_source="open_food_facts",
        )
