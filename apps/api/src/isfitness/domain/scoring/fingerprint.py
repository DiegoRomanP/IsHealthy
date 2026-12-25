"""Huella de producto: SHA-256 de JSON canónico (.docs/architecture/overview.md §3).

Incluye nombre y marca normalizados, ingredientes normalizados y ordenados,
y tabla nutricional por porción redondeada a 1 decimal. Así dos
reformulaciones o variantes con igual nombre/marca no colisionan, y dos
fotos del mismo producto producen la misma huella.

Se persiste el hex digest (64 chars); la API lo presenta con prefijo
"sha256:" (.docs/backend/api.md §9).
"""
from __future__ import annotations

import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal
from typing import Sequence

from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.scoring.normalization import normalize_text

_ONE_DECIMAL = Decimal("0.1")


def _quantize_decimal(value: Decimal | None) -> str | None:
    if value is None:
        return None
    rounded = value.quantize(_ONE_DECIMAL, rounding=ROUND_HALF_UP)
    return format(rounded, "f")


def _nutrition_payload(nutrition: NutritionPerServing | None) -> dict[str, str | None]:
    if nutrition is None:
        return {
            "serving_size": None,
            "calories_kcal": None,
            "sugars_g": None,
            "added_sugars_g": None,
            "sodium_mg": None,
            "saturated_fat_g": None,
            "fiber_g": None,
            "protein_g": None,
        }
    serving_size = (
        normalize_text(nutrition.serving_size) if nutrition.serving_size else None
    )
    return {
        "serving_size": serving_size,
        "calories_kcal": _quantize_decimal(nutrition.calories_kcal),
        "sugars_g": _quantize_decimal(nutrition.sugars_g),
        "added_sugars_g": _quantize_decimal(nutrition.added_sugars_g),
        "sodium_mg": _quantize_decimal(nutrition.sodium_mg),
        "saturated_fat_g": _quantize_decimal(nutrition.saturated_fat_g),
        "fiber_g": _quantize_decimal(nutrition.fiber_g),
        "protein_g": _quantize_decimal(nutrition.protein_g),
    }


def compute_fingerprint(
    name: str,
    brand: str | None,
    ingredients: Sequence[str] = (),
    nutrition: NutritionPerServing | None = None,
) -> str:
    normalized_ingredients = sorted(
        normalized
        for raw in ingredients
        if (normalized := normalize_text(raw))
    )
    payload = {
        "name": normalize_text(name),
        "brand": normalize_text(brand or ""),
        "ingredients": normalized_ingredients,
        "nutrition": _nutrition_payload(nutrition),
    }
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
