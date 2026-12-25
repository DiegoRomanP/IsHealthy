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
_BACK_ONLY_FALLBACK_NAME = "Producto escaneado (reverso)"

_INGREDIENT_ANCHORS = (
    "harina",
    "azucar",
    "grasa vegetal",
    "sal",
    "emulsionante",
    "lecitina",
    "colorante",
    "regulador",
    "agua carbonatada",
    "leche",
)

_INGREDIENTS_START_RE = re.compile(
    r"^\s*(?:ingredientes|ingredients)\s*[:.\-]?\s*(.*)$",
    re.IGNORECASE,
)

_STOP_MARKERS_PATTERN = (
    r"(?:\b(?:puede\s+contener|contiene|al[eé]rgenos|allergens|contains|"
    r"declaraci[oó]n\s+nutrimental|hecho\s+en|elaborado\s+en|"
    r"composici[oó]n\s+centesimal|conservar|informaci[oó]n\s+al\s+consumidor|"
    r"consumir|best\s+before|best\s+bef)\b\s*[:.\-]?|"
    r"\bd\.?\s*r\.?(?=\s|$|[©,.])|©)"
)
_STOP_MARKERS_RE = re.compile(_STOP_MARKERS_PATTERN, re.IGNORECASE)
_STOP_MARKERS_WITH_EN_RE = re.compile(
    r"(?:" + _STOP_MARKERS_PATTERN + r"|\bingredients\s*[:.\-]?)",
    re.IGNORECASE,
)

_NUTRITION_STOP_RE = re.compile(
    r"\b(?:informacion\s+nutricional|declaracion\s+nutrimental|"
    r"nutrition\s+facts|valores\s+nutricionales|"
    r"valor\s+energetico|contenido\s+energetico|taman?o\s+de\s+porcion|"
    r"serving\s+size|porcion\s*:|por\s+100\s*(?:g|gr|ml)\b|"
    r"per\s+100\s*(?:g|gr|ml)\b|calorias\b|calories\b|energia\b|"
    r"cantidad(?:es)?\s+por\s+porcion|amount\s+per\s+serving|"
    r"composicion\s+centesimal|hecho\s+en|elaborado\s+en|"
    r"conservar|informacion\s+al\s+consumidor|consumir|"
    r"best\s+before|best\s+bef)\b",
    re.IGNORECASE,
)

_BOILERPLATE_NAME_RE = re.compile(
    r"^(?:informacion|nutricional|informacion\s+nutricional|"
    r"declaracion\s+nutrimental|nutricion\s*/\s*nutrition\s+facts|"
    r"nutrition\s+facts|nutricion|"
    r"nueva\s+mezcla\s+de\s+edulcorantes|"
    r"cantidad(?:es)?\s+por\s+porcion|porcion(?:es)?\s*/\s*servings?|"
    r"ingredientes|ingredients)$",
    re.IGNORECASE,
)

_WEIGHT_ONLY_RE = re.compile(
    r"^\s*(?:cont\.?\s*neto|peso\s+neto|net\s+wt\.?)?\s*\d+(?:[.,]\d+)?\s*(?:g|gr|kg|ml|l|oz)\s*\.?\s*$",
    re.IGNORECASE,
)

_SERVING_SIZE_RE = re.compile(
    r"(?:taman?o\s+de\s+porcion|porcion|serving\s+size)\s*:?\s*"
    r"(?:[^(\n]{0,25}\(\s*(\d+(?:[.,]\d+)?)\s*(g|gr|ml|l|oz)\s*\)|"
    r"(\d+(?:[.,]\d+)?)\s*(g|gr|ml|l|oz)\b)",
    re.IGNORECASE,
)

_PER_100_RE = re.compile(
    r"(?:\b(?:por|per)\s*100\s*(g|gr|ml)\b|/\s*100\s*(g|gr|ml)\b)",
    re.IGNORECASE,
)
_COLUMN_HEADER_RE = re.compile(r"^\s*100\s*(ml|g|gr)\s*$", re.IGNORECASE)
_PERCENT_HEADER_RE = re.compile(r"^\s*%\s*(?:rd|vd|dv|idr)\s*$", re.IGNORECASE)

_CALORIES_KCAL_RE = re.compile(
    r"(?:valor\s+energetico|contenido\s+energetico|energia|energy|calorias|calories).{0,30}?(\d+(?:[.,]\d+)?)\s*kcal\b",
    re.IGNORECASE,
)
_CALORIES_PLAIN_RE = re.compile(
    r"\b(?:calorias|calories)\s*:?\s*(\d+(?:[.,]\d+)?)\b",
    re.IGNORECASE,
)
_ENERGY_SLASH_RE = re.compile(
    r"(?:valor\s+energetico|contenido\s+energetico|energia|energy)"
    r"(?:\s*\(\s*(kcal|kj)\s*/\s*(kj|kcal)\s*\))?"
    r"\s*:?\s*(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\b",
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
    r"(?:grasas?\s+saturadas?|\bsaturadas?\b|saturated\s+fat|sat\.?\s*fat)\D{0,15}?(\d+(?:[.,]\d+)?)\s*g\b",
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
_OCR_ZERO_UNIT_RE = re.compile(r"\bo\s*(g|mg|kcal)\b", re.IGNORECASE)
_LEADING_VALUE_RE = re.compile(r"^\s*\d+(?:[.,]\d+)?\s*(?:kcal|mg|g)\b", re.IGNORECASE)
_NUMERIC_CELL_RE = re.compile(
    r"^\s*(\d+(?:[.,]\d+)?(?:\s*/\s*\d+(?:[.,]\d+)?)?)\s*(%)?\s*$"
)
_NUTRIENT_ONLY_RE = re.compile(
    r"^\s*(valor\s+energetico|contenido\s+energetico|energia|energy|calorias|calories|"
    r"azucares?\s+anadidos?|added\s+sugars?|azucares?(?:\s+totales)?|total\s+sugars?|sugars?|"
    r"sodio|sodium|sal|salt|grasas?\s+saturadas?|saturadas?|saturated\s+fat|sat\.?\s*fat|"
    r"fibra(?:\s+dietetica|\s+alimentaria)?|dietary\s+fiber|fiber|fibre|"
    r"proteinas?|proteins?)"
    r"(?:\s*\(\s*(kcal(?:\s*/\s*kj)?|kj(?:\s*/\s*kcal)?|mg|g)\s*\))?\s*:?\s*$",
    re.IGNORECASE,
)
_INLINE_SPLIT_RE = re.compile(r"[·•]+")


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


def _is_clipped_ingredients_line(raw: str, soft: str) -> bool:
    if "," not in raw or _NUTRITION_STOP_RE.search(soft) or _BOILERPLATE_NAME_RE.match(soft):
        return False
    stripped = raw.lstrip()
    if stripped.startswith((":", ".")) and any(ch.isalpha() for ch in stripped):
        return True
    hits = sum(1 for anchor in _INGREDIENT_ANCHORS if anchor in soft)
    return hits >= 3


def _strip_stop_markers(segment: str, *, stop_at_english: bool) -> tuple[str, bool]:
    pattern = _STOP_MARKERS_WITH_EN_RE if stop_at_english else _STOP_MARKERS_RE
    match = pattern.search(segment)
    if match is None:
        return segment, False
    return segment[: match.start()].strip(" .,"), True


def _extract_ingredients_block(lines: Sequence[OcrLine]) -> tuple[tuple[str, ...], set[int]]:
    raw_texts = [line.text.strip() for line in lines]
    start_idx: int | None = None
    first_chunk = ""
    stop_at_english = False

    english_idx: int | None = None
    english_first_chunk = ""
    for idx, text in enumerate(raw_texts):
        soft = _soft_normalize(text)
        match = _INGREDIENTS_START_RE.match(soft)
        if match is not None:
            colon_match = re.match(
                r"^\s*(?:ingredientes|ingredients)\s*[:.\-]?\s*(.*)$",
                text,
                re.IGNORECASE,
            )
            chunk = colon_match.group(1).strip() if colon_match is not None else ""
            if soft.startswith("ingredientes"):
                start_idx = idx
                stop_at_english = True
                first_chunk = chunk
                break
            if english_idx is None:
                english_idx = idx
                english_first_chunk = chunk

    if start_idx is None:
        search_end = english_idx if english_idx is not None else len(raw_texts)
        for idx in range(search_end):
            text = raw_texts[idx]
            soft = _soft_normalize(text)
            if _is_clipped_ingredients_line(text, soft):
                start_idx = idx
                stop_at_english = True
                first_chunk = text.lstrip(" :.-").strip()
                break

    if start_idx is None and english_idx is not None:
        start_idx = english_idx
        stop_at_english = False
        first_chunk = english_first_chunk

    if start_idx is None:
        return (), set()

    consumed: set[int] = {start_idx}
    chunks: list[str] = []

    if first_chunk:
        cleaned, stopped = _strip_stop_markers(
            first_chunk, stop_at_english=stop_at_english
        )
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
        if stop_at_english and re.match(r"^\s*ingredients\s*[:.\-]?", soft):
            break
        consumed.add(idx)
        cleaned, stopped = _strip_stop_markers(
            text, stop_at_english=stop_at_english
        )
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
        if idx in ingredient_indices:
            break
        if _BOILERPLATE_NAME_RE.match(soft):
            continue
        if _NUTRITION_STOP_RE.search(soft):
            break
        header.append(text)
    return header


def _extract_name_and_brand(
    header_lines: Sequence[str],
    *,
    has_any_lines: bool,
    from_front: bool,
) -> tuple[str, str | None]:
    filtered = [
        line
        for line in header_lines
        if not _BOILERPLATE_NAME_RE.match(_soft_normalize(line))
    ]
    if not filtered:
        if has_any_lines and not from_front:
            return _BACK_ONLY_FALLBACK_NAME, None
        return "", None
    name = filtered[0]
    brand: str | None = None
    if len(filtered) >= 2:
        candidate = filtered[1]
        if (
            not _WEIGHT_ONLY_RE.match(candidate)
            and not extract_front_claims("", candidate)
            and len(candidate) <= 40
        ):
            brand = candidate
    return name, brand


def _expand_nutrition_candidates(
    lines: Sequence[OcrLine],
    ingredient_indices: set[int],
) -> list[str]:
    expanded: list[str] = []
    for idx, line in enumerate(lines):
        if idx in ingredient_indices or not line.text.strip():
            continue
        for part in _INLINE_SPLIT_RE.split(line.text):
            soft = _soft_normalize(part)
            if not soft:
                continue
            soft = _OCR_ZERO_UNIT_RE.sub(r"0 \1", soft)
            expanded.append(soft)
    return expanded


def _detect_column_headers(candidates: Sequence[str]) -> list[str]:
    columns: list[str] = []
    for line in candidates:
        col_match = _COLUMN_HEADER_RE.match(line)
        if col_match is not None:
            col = f"100 {_normalize_unit(col_match.group(1))}"
            if col not in columns:
                columns.append(col)
    return columns


def _default_unit_for_nutrient(label: str, unit_hint: str | None) -> str:
    if unit_hint:
        low = unit_hint.lower()
        if "kcal" in low:
            return "kcal"
        return low
    if any(k in label for k in ("energia", "energy", "caloria", "calorie")):
        return "kcal"
    if "sodio" in label or "sodium" in label:
        return "mg"
    return "g"


def _pick_energy_from_slash(raw: str, unit_hint: str | None) -> str:
    left_s, right_s = (part.strip() for part in raw.split("/", 1))
    left_d = _to_decimal(left_s)
    right_d = _to_decimal(right_s)
    hint = (unit_hint or "").lower().replace(" ", "")
    if hint.startswith("kj/kcal") and left_d is not None and right_d is not None and left_d > right_d:
        return right_s
    if left_d is not None and right_d is not None and left_d > right_d and not hint.startswith("kcal/kj"):
        return right_s
    return left_s


def _build_nutrition_lines(
    candidates: Sequence[str],
    serving_size: str | None,
) -> list[str]:
    columns = _detect_column_headers(candidates)
    preferred_col = 0
    if serving_size and serving_size.endswith(" g") and "100 g" in columns:
        preferred_col = columns.index("100 g")

    merged: list[str] = []
    idx = 0
    while idx < len(candidates):
        current = candidates[idx]
        if _COLUMN_HEADER_RE.match(current) or _PERCENT_HEADER_RE.match(current):
            idx += 1
            continue
        nutrient_match = _NUTRIENT_ONLY_RE.match(current)
        if nutrient_match is not None and idx + 1 < len(candidates):
            if _LEADING_VALUE_RE.match(candidates[idx + 1]):
                merged.append(f"{nutrient_match.group(1)}: {candidates[idx + 1]}")
                idx += 2
                continue
            numeric_values: list[str] = []
            lookahead = idx + 1
            while lookahead < len(candidates) and lookahead <= idx + 3:
                cell = candidates[lookahead]
                if _COLUMN_HEADER_RE.match(cell) or _PERCENT_HEADER_RE.match(cell):
                    break
                cell_match = _NUMERIC_CELL_RE.match(cell)
                if cell_match is None:
                    break
                if cell_match.group(2) != "%":
                    numeric_values.append(cell_match.group(1))
                lookahead += 1
            if numeric_values:
                label = nutrient_match.group(1)
                unit_hint = nutrient_match.group(2)
                unit = _default_unit_for_nutrient(label, unit_hint)
                chosen = (
                    numeric_values[preferred_col]
                    if preferred_col < len(numeric_values)
                    else numeric_values[0]
                )
                if "/" in chosen:
                    chosen = _pick_energy_from_slash(chosen, unit_hint)
                merged.append(f"{label}: {chosen} {unit}")
                idx = lookahead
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


def _first_energy_slash_decimal(lines: Sequence[str]) -> Decimal | None:
    for line in lines:
        match = _ENERGY_SLASH_RE.search(line)
        if match is None:
            continue
        first_unit = (match.group(1) or "").lower()
        second_unit = (match.group(2) or "").lower()
        left_s, right_s = match.group(3), match.group(4)
        unit_hint = f"{first_unit}/{second_unit}" if first_unit and second_unit else None
        chosen = _pick_energy_from_slash(f"{left_s}/{right_s}", unit_hint)
        value = _to_decimal(chosen)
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


def _parse_nutrition(
    lines: Sequence[str],
    serving_size: str | None,
    serving_amount: Decimal | None,
) -> NutritionPerServing:
    per_100_unit = _parse_per_100_unit(lines)

    scale_factor: Decimal | None = None
    if per_100_unit is not None:
        if serving_amount is not None and serving_amount != _HUNDRED:
            scale_factor = serving_amount / _HUNDRED
        elif serving_size is None:
            serving_size = f"100 {per_100_unit}"

    calories = _first_match_decimal((_CALORIES_KCAL_RE, _CALORIES_PLAIN_RE), lines)
    if calories is None:
        calories = _first_energy_slash_decimal(lines)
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
    name, brand = _extract_name_and_brand(
        header_lines,
        has_any_lines=bool(lines or front_lines),
        from_front=bool(front_lines),
    )
    front_text = " ".join(header_lines)
    claim_name = "" if name == _BACK_ONLY_FALLBACK_NAME else name
    front_claims = extract_front_claims(claim_name, front_text)
    nutrition_candidates = _expand_nutrition_candidates(lines, ingredient_indices)
    serving_size, serving_amount = _parse_serving_size(nutrition_candidates)
    nutrition_lines = _build_nutrition_lines(nutrition_candidates, serving_size)
    nutrition = _parse_nutrition(nutrition_lines, serving_size, serving_amount)
    return ExtractedProductData(
        name=name,
        brand=brand,
        ingredients=ingredients,
        nutrition=nutrition,
        front_claims=front_claims,
        ocr_confidence=_mean_confidence(lines, front_lines),
        recognition_source="ocr_fast",
    )
