"""Fingerprint canónico: incluye ingredientes normalizados y nutrición."""
from __future__ import annotations

from decimal import Decimal

from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.scoring.fingerprint import compute_fingerprint


def _nutrition(**overrides) -> NutritionPerServing:
    values = {
        "serving_size": "40 g",
        "calories_kcal": Decimal("180"),
        "sugars_g": Decimal("8.2"),
        "added_sugars_g": Decimal("6.0"),
        "sodium_mg": Decimal("210"),
        "saturated_fat_g": Decimal("1.2"),
        "fiber_g": Decimal("2.0"),
        "protein_g": Decimal("3.5"),
    }
    values.update(overrides)
    return NutritionPerServing(**values)


def test_ingredientes_y_nutricion_cambian_fingerprint():
    base = compute_fingerprint(
        "Barrita Crunchy", "NutriBar", ("azúcar", "harina de trigo"), _nutrition()
    )
    other_ingredients = compute_fingerprint(
        "Barrita Crunchy", "NutriBar", ("azúcar", "avena"), _nutrition()
    )
    other_nutrition = compute_fingerprint(
        "Barrita Crunchy",
        "NutriBar",
        ("azúcar", "harina de trigo"),
        _nutrition(sugars_g=Decimal("9.0")),
    )
    assert base != other_ingredients
    assert base != other_nutrition


def test_normalizacion_y_orden_de_ingredientes_no_afectan_fingerprint():
    left = compute_fingerprint(
        "Barrita Crunchy",
        "NutriBar",
        ("Azúcar", "Jarabe de Maíz"),
        _nutrition(sugars_g=Decimal("8.20")),
    )
    right = compute_fingerprint(
        "BARRITA CRUNCHY",
        "nutribar",
        ("jarabe de maiz", "azucar"),
        _nutrition(sugars_g=Decimal("8.2")),
    )
    assert left == right


def test_nutricion_ausente_difiere_de_nutricion_cero():
    with_nutrition = compute_fingerprint(
        "Producto", None, ("sal",), _nutrition(calories_kcal=Decimal("0"))
    )
    without_nutrition = compute_fingerprint("Producto", None, ("sal",), None)
    assert with_nutrition != without_nutrition
