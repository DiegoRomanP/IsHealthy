from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.ports.extractor import ExtractedProductData
from isfitness.domain.ports.vision_pipeline import OcrLine
from isfitness.domain.scoring.claims_auditor import extract_front_claims

_ONE_DECIMAL = Decimal("0.1")
_HUNDRED = Decimal("100")
_SALT_TO_SODIUM_MG = Decimal("400")
_THOUSAND = Decimal("1000")

_INGREDIENTS_START_RE = re.compile(
    r"^\s*(?:ingredientes|ingredients)\s*[:.\-]?\s*(.*)$",
    re.IGNORECASE,
)

_ALLERGEN_SPLIT_RE = re.compile(
    r"\b(?:puede\s+contener|contiene|alergenos|allergens|contains)\s*[:.\-]?",
    re.IGNORECASE,
)

_NUTRITION_STOP_RE = re.compile(
    r"\b(?:informacion\s+nutricional|nutrition\s+facts|valores\s+nutricionales|"
    r"valor\s+energetico|tamano\s+de\s+porcion|serving\s+size|porcion\s*:|"
    r"por\s+100\s*(?:g|gr|ml)\b|per\s+100\s*(?:g|gr|ml)\b|"
    r"calorias\b|calories\b|energia\b|cantidad\s+por\s+porcion|amount\s+per\s+serving)\b",
    re.IGNORECASE,
)

_WEIGHT_ONLY_RE = re.compile(
    r"^\s*(?:cont\.?\s*neto|peso\s+neto|net\s+wt\.?)?\s*\d+(?:[.,]\d+)?\s*(?:g|gr|kg|ml|l|oz)\s*\.?\s*$",
    re.IGNORECASE,
)

_SERVING_SIZE_RE = re.compile(
    r"(?:tamano\s+de\s+porcion|porcion|serving\s+size)\s*:?\s*"
    r"(?:[^(\n]{0,25}\(\s*(\d+(?:[.,]\d+)?)\s*(g|gr|ml|l|oz)\s*\)|"
    r"(\d+(?:[.,]\d+)?)\s*(g|gr|ml|l|oz)\b)",
    re.IGNORECASE,
)

_PER_100_RE = re.compile(
    r"(?:\b(?:por|per)\s*100\s*(g|gr|ml)\b|/\s*100\s*(g|gr|ml)\b)",
    re.IGNORECASE,
)

_CALORIES_KCAL_RE = re.compile(
    r"(?:valor\s+energetico|energia|energy|calorias|calories).{0,30}?(\d+(?:[.,]\d+)?)\s*kcal\b",
    re.IGNORECASE,
)
_CALORIES_PLAIN_RE = re.compile(
    r"\b(?:calorias|calories)\s*:?\s*(\d+(?:[.,]\d+)?)\b",
    re.IGNORECASE,
)
_ADDED_SUGARS_RE = re.compile(
    r"(?:azucares?\s+anadidos?|added\s+sugars?)\D{0,15}?(\d+(?:[.,]\d+)?)\s*g\b",
    re.IGNORECASE,
)
_INCLUDES_ADDED_SUGARS_RE = re.compile(
    r"includes?\s+(\d+(?:[.,]\d+)?)\s*g\s+added\s+sugars?\b",
    re.IGNORECASE,
)
_SUGARS_RE = re.compile(
    r"(?:azucares?(?:\s+totales)?|total\s+sugars?|sugars?)\D{0,15}?(\d+(?:[.,]\d+)?)\s*g\b",
    re.IGNORECASE,
)
_SODIUM_MG_RE = re.compile(
    r"(?:sodio|sodium)\D{0,15}?(\d+(?:[.,]\d+)?)\s*mg\b",
    re.IGNORECASE,
)
_SODIUM_G_RE = re.compile(
    r"(?:sodio|sodium)\D{0,15}?(\d+(?:[.,]\d+)?)\s*g\b",
    re.IGNORECASE,
)
_SALT_G_RE = re.compile(
    r"\b(?:sal|salt)\D{0,10}?(\d+(?:[.,]\d+)?)\s*g\b",
    re.IGNORECASE,
)
_SAT_FAT_RE = re.compile(
    r"(?:grasas?\s+saturadas?|saturated\s+fat|sat\.?\s*fat)\D{0,15}?(\d+(?:[.,]\d+)?)\s*g\b",
    re.IGNORECASE,
)
_FIBER_RE = re.compile(
    r"(?:fibra(?:\s+dietetica|\s+alimentaria)?|dietary\s+fiber|fiber|fibre)\D{0,15}?(\d+(?:[.,]\d+)?)\s*g\b",
    re.IGNORECASE,
)
_PROTEIN_RE = re.compile(
    r"(?:proteinas?|proteins?)\D{0,15}?(\d+(?:[.,]\d+)?)\s*g\b",
    re.IGNORECASE,
)
_LEADING_VALUE_RE = re.compile(r"^\s*\d+(?:[.,]\d+)?\s*(?:kcal|mg|g)\b", re.IGNORECASE)
_NUTRIENT_ONLY_RE = re.compile(
    r"^\s*(?:valor\s+energetico|energia|energy|calorias|calories|"
    r"azucares?\s+anadidos?|added\s+sugars?|azucares?(?:\s+totales)?|total\s+sugars?|sugars?|"
    r"sodio|sodium|sal|salt|grasas?\s+saturadas?|saturated\s+fat|sat\.?\s*fat|"
    r"fibra(?:\s+dietetica|\s+alimentaria)?|dietary\s+fiber|fiber|fibre|"
    r"proteinas?|proteins?)\s*:?\s*$",
    re.IGNORECASE,
)


def _soft_normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    value = unicodedata.normalize("NFD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return " ".join(value.lower().split())


def _to_decimal(raw: str) -> Decimal | None:
    cleaned = raw.replace(",", ".").strip()
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _quantize_one_decimal(value: Decimal) -> Decimal:
    return value.quantize(_ONE_DECIMAL, rounding=ROUND_HALF_UP)


def _normalize_unit(unit: str) -> str:
    low = unit.lower()
    if low == "gr":
        return "g"
    return low


def _split_top_level(text: str) -> tuple[str, ...]:
    items: list[str] = []
    current: list[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
            current.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            current.append(ch)
        elif ch in (",", ";") and depth == 0:
            item = " ".join("".join(current).split()).strip(" .")
            if item:
                items.append(item)
            current = []
        else:
            current.append(ch)
    tail = " ".join("".join(current).split()).strip(" .")
    if tail:
        items.append(tail)
    return tuple(items)


def _extract_ingredients_block(lines: Sequence[OcrLine]) -> tuple[tuple[str, ...], set[int]]:
    raw_texts = [line.text.strip() for line in lines]
    start_idx: int | None = None
    first_chunk = ""
    for idx, text in enumerate(raw_texts):
        soft = _soft_normalize(text)
        match = _INGREDIENTS_START_RE.match(soft)
        if match is not None:
            start_idx = idx
            colon_match = re.match(
                r"^\s*(?:ingredientes|ingredients)\s*[:.\-]?\s*(.*)$",
                text,
                re.IGNORECASE,
            )
            first_chunk = colon_match.group(1).strip() if colon_match is not None else ""
            break
    if start_idx is None:
        return (), set()

    consumed: set[int] = {start_idx}
    chunks: list[str] = []

    def _strip_allergens(segment: str) -> tuple[str, bool]:
        soft_seg = _soft_normalize(segment)
        match = _ALLERGEN_SPLIT_RE.search(soft_seg)
        if match is None:
            return segment, False
        raw_match = re.search(
            r"\b(?:puede\s+contener|contiene|al[eé]rgenos|allergens|contains)\s*[:.\-]?",
            segment,
            re.IGNORECASE,
        )
        cut = raw_match.start() if raw_match is not None else match.start()
        return segment[:cut].strip(), True

    if first_chunk:
        cleaned, stopped = _strip_allergens(first_chunk)
        if cleaned:
            chunks.append(cleaned)
        if stopped:
            return _split_top_level(" ".join(chunks)), consumed

    for idx in range(start_idx + 1, len(raw_texts)):
        text = raw_texts[idx]
        if not text:
            continue
        soft = _soft_normalize(text)
        if _NUTRITION_STOP_RE.search(soft):
            break
        consumed.add(idx)
        cleaned, stopped = _strip_allergens(text)
        if cleaned:
            chunks.append(cleaned)
        if stopped:
            break

    joined = ""
    for chunk in chunks:
        if not joined:
            joined = chunk
        elif joined.endswith("-"):
            joined = joined[:-1] + chunk
        else:
            joined = f"{joined} {chunk}"
    return _split_top_level(joined), consumed


def _extract_header_lines(
    lines: Sequence[OcrLine],
    front_lines: Sequence[OcrLine],
    ingredient_indices: set[int],
) -> list[str]:
    if front_lines:
        return [" ".join(line.text.split()) for line in front_lines if line.text.strip()]
    header: list[str] = []
    for idx, line in enumerate(lines):
        text = " ".join(line.text.split())
        if not text:
            continue
        soft = _soft_normalize(text)
        if idx in ingredient_indices or _NUTRITION_STOP_RE.search(soft):
            break
        header.append(text)
    return header


def _extract_name_and_brand(header_lines: Sequence[str]) -> tuple[str, str | None]:
    if not header_lines:
        return "", None
    name = header_lines[0]
    brand: str | None = None
    if len(header_lines) >= 2:
        candidate = header_lines[1]
        if (
            not _WEIGHT_ONLY_RE.match(candidate)
            and not extract_front_claims("", candidate)
            and len(candidate) <= 40
        ):
            brand = candidate
    return name, brand


def _build_nutrition_lines(
    lines: Sequence[OcrLine],
    ingredient_indices: set[int],
) -> list[str]:
    candidates = [
        _soft_normalize(line.text)
        for idx, line in enumerate(lines)
        if idx not in ingredient_indices and line.text.strip()
    ]
    merged: list[str] = []
    idx = 0
    while idx < len(candidates):
        current = candidates[idx]
        if (
            idx + 1 < len(candidates)
            and _NUTRIENT_ONLY_RE.match(current)
            and _LEADING_VALUE_RE.match(candidates[idx + 1])
        ):
            merged.append(f"{current}: {candidates[idx + 1]}")
            idx += 2
            continue
        merged.append(current)
        idx += 1
    return merged


def _first_match_decimal(
    patterns: Sequence[re.Pattern[str]],
    lines: Sequence[str],
    *,
    exclude_added: bool = False,
) -> Decimal | None:
    for line in lines:
        if exclude_added and ("anadid" in line or "added" in line):
            continue
        for pattern in patterns:
            match = pattern.search(line)
            if match is not None:
                value = _to_decimal(match.group(1))
                if value is not None:
                    return value
    return None


def _parse_serving_size(lines: Sequence[str]) -> tuple[str | None, Decimal | None]:
    for line in lines:
        match = _SERVING_SIZE_RE.search(line)
        if match is None:
            continue
        raw_num = match.group(1) or match.group(3)
        raw_unit = match.group(2) or match.group(4)
        value = _to_decimal(raw_num)
        if value is None:
            continue
        unit = _normalize_unit(raw_unit)
        serving_text = f"{raw_num.replace(',', '.')} {unit}"
        scale_amount = value * _THOUSAND if unit == "l" else value
        return serving_text, scale_amount
    return None, None


def _parse_per_100_unit(lines: Sequence[str]) -> str | None:
    for line in lines:
        match = _PER_100_RE.search(line)
        if match is not None:
            return _normalize_unit(match.group(1) or match.group(2))
    return None


def _scale_value(value: Decimal | None, factor: Decimal | None) -> Decimal | None:
    if value is None or factor is None:
        return value
    return _quantize_one_decimal(value * factor)


def _parse_nutrition(lines: Sequence[str]) -> NutritionPerServing:
    serving_size, serving_amount = _parse_serving_size(lines)
    per_100_unit = _parse_per_100_unit(lines)

    scale_factor: Decimal | None = None
    if per_100_unit is not None:
        if serving_amount is not None and serving_amount != _HUNDRED:
            scale_factor = serving_amount / _HUNDRED
        elif serving_size is None:
            serving_size = f"100 {per_100_unit}"

    calories = _first_match_decimal((_CALORIES_KCAL_RE, _CALORIES_PLAIN_RE), lines)
    added_sugars = _first_match_decimal(
        (_INCLUDES_ADDED_SUGARS_RE, _ADDED_SUGARS_RE), lines
    )
    sugars = _first_match_decimal((_SUGARS_RE,), lines, exclude_added=True)

    sodium = _first_match_decimal((_SODIUM_MG_RE,), lines)
    if sodium is None:
        sodium_g = _first_match_decimal((_SODIUM_G_RE,), lines)
        if sodium_g is not None:
            sodium = sodium_g * _THOUSAND
    if sodium is None:
        salt_g = _first_match_decimal((_SALT_G_RE,), lines)
        if salt_g is not None:
            sodium = salt_g * _SALT_TO_SODIUM_MG

    saturated_fat = _first_match_decimal((_SAT_FAT_RE,), lines)
    fiber = _first_match_decimal((_FIBER_RE,), lines)
    protein = _first_match_decimal((_PROTEIN_RE,), lines)

    return NutritionPerServing(
        serving_size=serving_size,
        calories_kcal=_scale_value(calories, scale_factor),
        sugars_g=_scale_value(sugars, scale_factor),
        added_sugars_g=_scale_value(added_sugars, scale_factor),
        sodium_mg=_scale_value(sodium, scale_factor),
        saturated_fat_g=_scale_value(saturated_fat, scale_factor),
        fiber_g=_scale_value(fiber, scale_factor),
        protein_g=_scale_value(protein, scale_factor),
    )


def _mean_confidence(lines: Sequence[OcrLine], front_lines: Sequence[OcrLine]) -> float | None:
    all_lines = (*front_lines, *lines)
    if not all_lines:
        return None
    mean = sum(line.confidence for line in all_lines) / len(all_lines)
    return max(0.0, min(1.0, mean))


def parse_ocr_label(
    lines: Sequence[OcrLine],
    *,
    front_lines: Sequence[OcrLine] = (),
) -> ExtractedProductData:
    ingredients, ingredient_indices = _extract_ingredients_block(lines)
    header_lines = _extract_header_lines(lines, front_lines, ingredient_indices)
    name, brand = _extract_name_and_brand(header_lines)
    front_text = " ".join(header_lines)
    front_claims = extract_front_claims(name, front_text)
    nutrition_lines = _build_nutrition_lines(lines, ingredient_indices)
    nutrition = _parse_nutrition(nutrition_lines)
    return ExtractedProductData(
        name=name,
        brand=brand,
        ingredients=ingredients,
        nutrition=nutrition,
        front_claims=front_claims,
        ocr_confidence=_mean_confidence(lines, front_lines),
        recognition_source="ocr_fast",
    )
