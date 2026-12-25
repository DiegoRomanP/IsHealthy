from __future__ import annotations

import re
from collections.abc import Sequence

from isfitness.domain.scoring.matching import IngredientMatch
from isfitness.domain.scoring.normalization import normalize_text

_E_NUMBER_RE = re.compile(r"\be-?[1-9]\d{2}[a-z]?\b")

_ULTRA_MARKERS = (
    "saborizante artificial",
    "colorante",
    "jarabe de maiz",
    "hfcs",
    "maltodextrina",
    "almidon modificado",
    "proteina aislada",
    "aceite hidrogenado",
    "emulsionante",
    "aspartamo",
    "sucralosa",
    "acesulfamo",
)

_CULINARY_STAPLES = frozenset(
    {"aceite", "sal", "azucar", "mantequilla", "miel", "harina", "vinagre"}
)

_PROCESSED_TRIGGER_RE = re.compile(r"\b(?:sal|azucar|aceite)\b")


def _contains_phrase(normalized_text: str, phrase: str) -> bool:
    return re.search(rf"\b{re.escape(phrase)}\b", normalized_text) is not None


def _is_additive(match: IngredientMatch) -> bool:
    return match.matched and match.category in ("aditivo", "riesgoso")


def _is_culinary_staple(normalized_text: str) -> bool:
    tokens = normalized_text.split()
    return bool(tokens) and tokens[0] in _CULINARY_STAPLES


def classify_nova(
    raw_ingredients: Sequence[str],
    matches: Sequence[IngredientMatch],
) -> int:
    non_empty = [item for item in raw_ingredients if normalize_text(item)]
    normalized_items = [normalize_text(item) for item in non_empty]
    lower_items = [item.lower() for item in non_empty]

    has_any_additive = any(_is_additive(match) for match in matches)
    has_cosmetic_additive = any(
        _is_additive(match) and (match.harm_score or 0) >= 30 for match in matches
    )
    has_e_number = any(_E_NUMBER_RE.search(item) for item in lower_items)
    has_ultra_marker = any(
        _contains_phrase(norm, marker)
        for norm in normalized_items
        for marker in _ULTRA_MARKERS
    )

    if (
        has_cosmetic_additive
        or has_e_number
        or has_ultra_marker
        or (len(non_empty) >= 8 and has_any_additive)
    ):
        return 4

    if (
        1 <= len(normalized_items) <= 2
        and not has_any_additive
        and all(_is_culinary_staple(norm) for norm in normalized_items)
    ):
        return 2

    processed_trigger_count = sum(
        1 for norm in normalized_items if _PROCESSED_TRIGGER_RE.search(norm)
    )
    if (
        has_any_additive
        or (3 <= len(normalized_items) <= 7 and processed_trigger_count >= 1)
        or processed_trigger_count >= 2
    ):
        return 3

    return 1
