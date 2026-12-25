from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal

from isfitness.domain.entities.claim_alert import ClaimAlert
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.scoring.matching import IngredientMatch
from isfitness.domain.scoring.normalization import normalize_text

_CLAIM_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("integral", re.compile(r"\b(?:integral(?:es)?|grano entero|whole grain)\b")),
    (
        "sin_azucar",
        re.compile(
            r"\b(?:sin azucares anadidos|sin azucar anadida|sin azucar|0 azucar|zero sugar|sugar free)\b"
        ),
    ),
    ("natural", re.compile(r"\b(?:100 natural(?:es)?|all natural|natural(?:es)?)\b")),
    (
        "sin_conservantes",
        re.compile(r"\b(?:sin conservantes|no preservatives|sin quimicos)\b"),
    ),
    (
        "light",
        re.compile(r"\b(?:light|diet|bajo en calorias|low fat)\b"),
    ),
    (
        "alto_en_proteina",
        re.compile(r"\b(?:alto en proteinas?|high protein|protein)\b"),
    ),
    ("artesanal", re.compile(r"\b(?:artesanal(?:es)?|artisan)\b")),
    ("organico", re.compile(r"\b(?:organic[oa]s?|organic)\b")),
)

_CANONICAL_CLAIMS = frozenset(key for key, _ in _CLAIM_PATTERNS)

_REFINED_FIRST_MARKERS = (
    "arroz blanco",
    "arroz pulido",
    "harina de trigo enriquecida",
    "harina de trigo refinada",
    "harina refinada",
    "semola refinada",
)

_CARAMEL_COLOR_RE = re.compile(r"\b(?:e-?150[cd]?|colorante caramelo|caramelo amonico)\b")

_HIDDEN_SUGAR_MARKERS = (
    "maltodextrina",
    "dextrosa",
    "jarabe de maiz",
    "jarabe de glucosa",
    "hfcs",
    "azucar invertido",
    "fructosa cristalina",
    "jugo concentrado",
)

_SWEETENER_MARKERS = (
    "aspartamo",
    "acesulfamo",
    "sucralosa",
    "ciclamato",
    "sacarina",
)

_SWEETENER_E_RE = re.compile(r"\be-?95[01245]\b")

_SYNTHETIC_E_RE = re.compile(r"\be-?[1-9]\d{2}[a-z]?\b")

_ARTIFICIAL_MARKERS = ("saborizante artificial", "colorante artificial")

_SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}

_MIN_WHOLE_GRAIN_FIBER = Decimal("2.5")
_MAX_SUGAR_FREE_ADDED = Decimal("0.5")
_MAX_LIGHT_SODIUM = Decimal("400")
_MAX_LIGHT_SAT_FAT = Decimal("3")
_MAX_LIGHT_SUGARS = Decimal("10")
_MIN_HIGH_PROTEIN = Decimal("8")


def _contains_phrase(normalized_text: str, phrase: str) -> bool:
    return re.search(rf"\b{re.escape(phrase)}\b", normalized_text) is not None


def _unique_evidence(items: Sequence[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(item for item in items if item))


def _effective_added_sugars(nutrition: NutritionPerServing) -> Decimal | None:
    if nutrition.added_sugars_g is not None:
        return nutrition.added_sugars_g
    return nutrition.sugars_g


def extract_front_claims(name: str, front_text: str = "") -> tuple[str, ...]:
    combined = normalize_text(f"{name} {front_text}")
    if not combined:
        return ()
    detected = {key for key, pattern in _CLAIM_PATTERNS if pattern.search(combined)}
    return tuple(sorted(detected))


def _resolve_active_claims(name: str, front_claims: Sequence[str]) -> set[str]:
    active = set(extract_front_claims(name))
    for claim in front_claims:
        if claim in _CANONICAL_CLAIMS:
            active.add(claim)
        else:
            active.update(extract_front_claims("", claim))
    return active


def _audit_whole_grain(
    raw_ingredients: Sequence[str],
    matches: Sequence[IngredientMatch],
    nutrition: NutritionPerServing,
) -> ClaimAlert | None:
    evidence: list[str] = []
    first_raw = next((item for item in raw_ingredients if normalize_text(item)), None)
    if first_raw is not None:
        first_norm = normalize_text(first_raw)
        if "integral" not in first_norm and any(
            _contains_phrase(first_norm, marker) for marker in _REFINED_FIRST_MARKERS
        ):
            evidence.append(first_raw)
    for raw in raw_ingredients:
        norm = normalize_text(raw)
        low = raw.lower()
        if _CARAMEL_COLOR_RE.search(low) or _CARAMEL_COLOR_RE.search(norm):
            evidence.append(raw)
    for match in matches:
        if (
            match.matched
            and match.category in ("aditivo", "riesgoso")
            and match.harm_score is not None
            and match.harm_score >= 50
        ):
            evidence.append(match.name or match.text)
    if nutrition.fiber_g is not None and nutrition.fiber_g < _MIN_WHOLE_GRAIN_FIBER:
        evidence.append(f"fibra: {nutrition.fiber_g} g")
    if not evidence:
        return None
    return ClaimAlert(
        code="MISLEADING_WHOLE_GRAIN",
        severity="high",
        claim_detected="integral",
        evidence=_unique_evidence(evidence),
        explanation="Se declara como integral pero presenta ingredientes refinados, aditivos de riesgo o poca fibra.",
    )


def _audit_sugar_free(
    raw_ingredients: Sequence[str],
    matches: Sequence[IngredientMatch],
    nutrition: NutritionPerServing,
) -> ClaimAlert | None:
    evidence: list[str] = []
    for raw in raw_ingredients:
        norm = normalize_text(raw)
        low = raw.lower()
        if any(_contains_phrase(norm, marker) for marker in _HIDDEN_SUGAR_MARKERS):
            evidence.append(raw)
        elif any(_contains_phrase(norm, marker) for marker in _SWEETENER_MARKERS):
            evidence.append(raw)
        elif _SWEETENER_E_RE.search(low) or _SWEETENER_E_RE.search(norm):
            evidence.append(raw)
    for match in matches:
        if not match.matched or not match.name:
            continue
        norm = normalize_text(match.name)
        if any(_contains_phrase(norm, marker) for marker in _HIDDEN_SUGAR_MARKERS) or any(
            _contains_phrase(norm, marker) for marker in _SWEETENER_MARKERS
        ):
            evidence.append(match.name)
    if nutrition.added_sugars_g is not None and nutrition.added_sugars_g > _MAX_SUGAR_FREE_ADDED:
        evidence.append(f"azucares añadidos: {nutrition.added_sugars_g} g")
    if not evidence:
        return None
    return ClaimAlert(
        code="MISLEADING_SUGAR_FREE",
        severity="high",
        claim_detected="sin_azucar",
        evidence=_unique_evidence(evidence),
        explanation="Se declara sin azúcar pero contiene azúcares añadidos, azúcares encubiertos o edulcorantes artificiales.",
    )


def _audit_natural(
    claim_detected: str,
    raw_ingredients: Sequence[str],
    matches: Sequence[IngredientMatch],
) -> ClaimAlert | None:
    evidence: list[str] = []
    for match in matches:
        if match.matched and match.category in ("aditivo", "riesgoso"):
            evidence.append(match.name or match.text)
    for raw in raw_ingredients:
        norm = normalize_text(raw)
        low = raw.lower()
        if _SYNTHETIC_E_RE.search(low) or any(
            _contains_phrase(norm, marker) for marker in _ARTIFICIAL_MARKERS
        ):
            evidence.append(raw)
    if not evidence:
        return None
    return ClaimAlert(
        code="MISLEADING_NATURAL_CLAIM",
        severity="high",
        claim_detected=claim_detected,
        evidence=_unique_evidence(evidence),
        explanation="Se promociona como natural, artesanal o sin conservantes pero incluye aditivos sintéticos.",
    )


def _audit_health_halo(
    nutrition: NutritionPerServing,
    score: int | None,
) -> ClaimAlert | None:
    evidence: list[str] = []
    added_sugars = _effective_added_sugars(nutrition)
    if score is not None and score < 50:
        evidence.append(f"score: {score}")
    if nutrition.sodium_mg is not None and nutrition.sodium_mg > _MAX_LIGHT_SODIUM:
        evidence.append(f"sodio: {nutrition.sodium_mg} mg")
    if nutrition.saturated_fat_g is not None and nutrition.saturated_fat_g > _MAX_LIGHT_SAT_FAT:
        evidence.append(f"grasas saturadas: {nutrition.saturated_fat_g} g")
    if added_sugars is not None and added_sugars > _MAX_LIGHT_SUGARS:
        evidence.append(f"azucares: {added_sugars} g")
    if not evidence:
        return None
    return ClaimAlert(
        code="MISLEADING_HEALTH_HALO",
        severity="medium",
        claim_detected="light",
        evidence=_unique_evidence(evidence),
        explanation="Se presenta como light pero tiene puntaje bajo o niveles elevados de sodio, grasas saturadas o azúcares.",
    )


def _audit_high_protein(nutrition: NutritionPerServing) -> ClaimAlert | None:
    evidence: list[str] = []
    added_sugars = _effective_added_sugars(nutrition)
    if nutrition.protein_g is not None and nutrition.protein_g < _MIN_HIGH_PROTEIN:
        evidence.append(f"proteina: {nutrition.protein_g} g")
    if (
        nutrition.protein_g is not None
        and added_sugars is not None
        and added_sugars > nutrition.protein_g
    ):
        evidence.append(f"azucares: {added_sugars} g > proteina: {nutrition.protein_g} g")
    if not evidence:
        return None
    return ClaimAlert(
        code="MISLEADING_HIGH_PROTEIN",
        severity="medium",
        claim_detected="alto_en_proteina",
        evidence=_unique_evidence(evidence),
        explanation="Se anuncia alto en proteína pero aporta menos de 8 g por porción o contiene más azúcar que proteína.",
    )


def audit_claims(
    name: str,
    front_claims: Sequence[str],
    raw_ingredients: Sequence[str],
    matches: Sequence[IngredientMatch],
    nutrition: NutritionPerServing,
    score: int | None = None,
) -> tuple[ClaimAlert, ...]:
    active_claims = _resolve_active_claims(name, front_claims)
    candidates: list[ClaimAlert] = []
    if "integral" in active_claims:
        alert = _audit_whole_grain(raw_ingredients, matches, nutrition)
        if alert is not None:
            candidates.append(alert)
    if "sin_azucar" in active_claims:
        alert = _audit_sugar_free(raw_ingredients, matches, nutrition)
        if alert is not None:
            candidates.append(alert)
    natural_claim = next(
        (c for c in ("natural", "sin_conservantes", "artesanal") if c in active_claims),
        None,
    )
    if natural_claim is not None:
        alert = _audit_natural(natural_claim, raw_ingredients, matches)
        if alert is not None:
            candidates.append(alert)
    if "light" in active_claims:
        alert = _audit_health_halo(nutrition, score)
        if alert is not None:
            candidates.append(alert)
    if "alto_en_proteina" in active_claims:
        alert = _audit_high_protein(nutrition)
        if alert is not None:
            candidates.append(alert)

    ordered = sorted(candidates, key=lambda a: (_SEVERITY_ORDER.get(a.severity, 9), a.code))
    deduped: list[ClaimAlert] = []
    seen: set[str] = set()
    for alert in ordered:
        if alert.code in seen:
            continue
        seen.add(alert.code)
        deduped.append(alert)
    return tuple(deduped)
