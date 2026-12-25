"""Motor de salud determinista (.docs/backend/scoring.md §§1-6) — FUNCIÓN PURA.

score = clamp(50 + puntos_nutricionales − penalización_aditivos, 0, 100)

Sin red, sin reloj, sin aleatoriedad, sin estado global: misma entrada →
mismo score, siempre. Aritmética Decimal con ROUND_HALF_UP; el score se
redondea a entero. La IA (Gemini) SOLO extrae datos; esta fórmula puntúa.
"""
from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Sequence

from isfitness.domain.entities.health_score import HealthScore, Warning
from isfitness.domain.entities.ingredient import Ingredient
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.ports.extractor import ExtractedProductData
from isfitness.domain.scoring.matching import IngredientMatch, match_ingredients

_BASE = Decimal(50)
_PENALTY_CAP = Decimal(40)
_ADDITIVE_FACTOR = Decimal("0.2")
_ZERO = Decimal(0)

# Umbrales "banda 0" (.docs/backend/scoring.md §2) usados en warnings de nutrientes.
HEALTHY_ADDED_SUGARS_G = Decimal(5)
HEALTHY_SODIUM_MG = Decimal(120)
HEALTHY_SATURATED_FAT_G = Decimal("1.5")


def _int(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _sugar_points(added_g: Decimal | None) -> int:
    if added_g is None:
        return 0
    if added_g <= 5:
        return 0
    if added_g <= 10:
        return -5
    if added_g <= 20:
        return -10
    return -15


def _sodium_points(sodium_mg: Decimal | None) -> int:
    if sodium_mg is None:
        return 0
    if sodium_mg <= 120:
        return 0
    if sodium_mg <= 400:
        return -5
    if sodium_mg <= 600:
        return -10
    return -15


def _saturated_fat_points(sat_g: Decimal | None) -> int:
    if sat_g is None:
        return 0
    if sat_g <= Decimal("1.5"):
        return 0
    if sat_g <= 3:
        return -4
    if sat_g <= 5:
        return -8
    return -12


def _fiber_points(fiber_g: Decimal | None) -> int:
    if fiber_g is None:
        return 0
    if fiber_g >= 3:
        return 10
    if fiber_g > Decimal("1.5"):
        return 5
    return 0


def _protein_points(protein_g: Decimal | None) -> int:
    if protein_g is None:
        return 0
    if protein_g >= 8:
        return 10
    if protein_g > 4:
        return 5
    return 0


def _effective_added_sugars(nutrition: NutritionPerServing) -> Decimal | None:
    """Azúcares añadidos si se declaran; si no, totales (regla conservativa)."""
    if nutrition.added_sugars_g is not None:
        return nutrition.added_sugars_g
    return nutrition.sugars_g


def _bonus_points(
    added_g: Decimal | None,
    sodium_mg: Decimal | None,
    sat_g: Decimal | None,
    has_high_harm: bool,
) -> int:
    """+5 solo si los 4 condiciones se cumplen; dato ausente → 0."""
    if added_g is None or sodium_mg is None or sat_g is None:
        return 0
    if added_g <= 5 and sodium_mg <= 120 and sat_g <= Decimal("1.5") and not has_high_harm:
        return 5
    return 0


def additive_penalty(matches: Sequence[IngredientMatch]) -> Decimal:
    """Σ harm×0.2 de aditivos/riesgosos dedupe por nombre canónico, tope 40."""
    seen: set[str] = set()
    total = _ZERO
    for m in matches:
        if not m.matched or m.category not in ("aditivo", "riesgoso"):
            continue
        assert m.name is not None and m.harm_score is not None
        if m.name in seen:  # repeticiones cuentan una sola vez
            continue
        seen.add(m.name)
        total += Decimal(m.harm_score) * _ADDITIVE_FACTOR
    return min(_PENALTY_CAP, total)


def _fmt(value: Decimal) -> str:
    return str(value)


def _ingredient_warnings(matches: Sequence[IngredientMatch]) -> list[Warning]:
    rows = sorted(
        (m for m in matches if m.matched and (m.harm_score or 0) >= 50),
        key=lambda m: (-(m.harm_score or 0), m.name or ""),
    )
    warnings: list[Warning] = []
    seen: set[str] = set()
    for m in rows:
        assert m.name is not None and m.category is not None
        code = re.sub(r"[^0-9a-z]+", "_", m.name).strip("_").upper()
        if code in seen:
            continue
        seen.add(code)
        warnings.append(
            Warning(
                type="ingredient",
                code=code,
                message=f"Contiene {m.name} ({m.category}).",
            )
        )
    return warnings


def _nutrient_warnings(
    nutrition: NutritionPerServing, added_g: Decimal | None
) -> list[Warning]:
    """Orden fijo: azúcares añadidos → sodio → grasas saturadas."""
    warnings: list[Warning] = []
    if added_g is not None and _sugar_points(added_g) < 0:
        warnings.append(
            Warning(
                type="nutrient",
                code="ADDED_SUGARS",
                message=(
                    f"Azúcares añadidos elevados: {_fmt(added_g)} g por porción "
                    f"(umbral saludable: {_fmt(HEALTHY_ADDED_SUGARS_G)} g)."
                ),
            )
        )
    if nutrition.sodium_mg is not None and _sodium_points(nutrition.sodium_mg) < 0:
        warnings.append(
            Warning(
                type="nutrient",
                code="SODIUM",
                message=(
                    f"Sodio elevado: {_fmt(nutrition.sodium_mg)} mg por porción "
                    f"(umbral saludable: {_fmt(HEALTHY_SODIUM_MG)} mg)."
                ),
            )
        )
    if (
        nutrition.saturated_fat_g is not None
        and _saturated_fat_points(nutrition.saturated_fat_g) < 0
    ):
        warnings.append(
            Warning(
                type="nutrient",
                code="SATURATED_FAT",
                message=(
                    f"Grasas saturadas elevadas: {_fmt(nutrition.saturated_fat_g)} g "
                    f"por porción (umbral saludable: {_fmt(HEALTHY_SATURATED_FAT_G)} g)."
                ),
            )
        )
    return warnings


def classify(score: int) -> str:
    if score >= 70:
        return "saludable"
    if score >= 40:
        return "moderado"
    return "no_saludable"


def score(
    extracted: ExtractedProductData,
    ingredients: Sequence[Ingredient],
    *,
    matches: Sequence[IngredientMatch] | None = None,
) -> HealthScore:
    """Puntúa datos extraídos contra la tabla de ingredientes. Pura.

    `matches` permite reutilizar un matching ya calculado por el caso de uso
    (evita re-matchear dos veces los mismos ingredientes).
    """
    if matches is None:
        matches = match_ingredients(extracted.ingredients, ingredients)
    nutrition = extracted.nutrition
    added_g = _effective_added_sugars(nutrition)

    p_sugars = _sugar_points(added_g)
    p_sodium = _sodium_points(nutrition.sodium_mg)
    p_sat = _saturated_fat_points(nutrition.saturated_fat_g)
    p_fiber = _fiber_points(nutrition.fiber_g)
    p_protein = _protein_points(nutrition.protein_g)
    has_high_harm = any(m.matched and (m.harm_score or 0) >= 50 for m in matches)
    bonus = _bonus_points(added_g, nutrition.sodium_mg, nutrition.saturated_fat_g, has_high_harm)

    nutritional = Decimal(p_sugars + p_sodium + p_sat + p_fiber + p_protein + bonus)
    penalty = additive_penalty(matches)

    total = _BASE + nutritional - penalty
    clamped = min(Decimal(100), max(_ZERO, total))
    final = _int(clamped)

    return HealthScore(
        score=final,
        classification=classify(final),
        warnings=tuple(_ingredient_warnings(matches) + _nutrient_warnings(nutrition, added_g)),
    )
