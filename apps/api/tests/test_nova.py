from __future__ import annotations

from isfitness.domain.scoring.matching import IngredientMatch
from isfitness.domain.scoring.nova import classify_nova


def test_nova_1_for_single_whole_ingredient() -> None:
    assert classify_nova(["arroz integral"], []) == 1


def test_nova_1_for_multiple_whole_ingredients_without_salt_sugar_oil() -> None:
    assert classify_nova(["avena integral", "almendras", "semillas de chia"], []) == 1


def test_nova_1_for_empty_ingredients() -> None:
    assert classify_nova([], []) == 1


def test_nova_2_for_single_culinary_staple() -> None:
    assert classify_nova(["aceite de oliva extra virgen"], []) == 2


def test_nova_2_for_two_culinary_staples() -> None:
    assert classify_nova(["aceite de oliva", "sal marina"], []) == 2


def test_nova_2_for_honey_and_vinegar() -> None:
    assert classify_nova(["miel pura"], []) == 2
    assert classify_nova(["vinagre de manzana"], []) == 2


def test_nova_3_for_processed_food_with_salt_and_oil() -> None:
    assert classify_nova(["garbanzos", "agua", "sal", "aceite de oliva"], []) == 3


def test_nova_3_for_food_with_low_harm_preservative_without_ultra_markers() -> None:
    matches = [
        IngredientMatch(
            text="acido sorbico",
            matched=True,
            name="acido sorbico",
            harm_score=20,
            category="aditivo",
        ),
    ]
    assert classify_nova(["lentejas", "agua", "sal", "acido sorbico"], matches) == 3


def test_nova_4_for_additive_with_harm_score_at_least_30() -> None:
    matches = [
        IngredientMatch(
            text="sorbato de potasio",
            matched=True,
            name="potasio sorbato",
            harm_score=30,
            category="aditivo",
        ),
    ]
    assert classify_nova(["pan", "agua", "sorbato de potasio"], matches) == 4


def test_nova_4_for_e_number_in_raw_ingredients() -> None:
    assert classify_nova(["agua", "azucar", "E-150d"], []) == 4


def test_nova_4_for_ultra_processed_text_markers() -> None:
    assert classify_nova(["leche", "saborizante artificial"], []) == 4
    assert classify_nova(["harina", "jarabe de maiz alta fructosa"], []) == 4
    assert classify_nova(["suero", "proteina aislada", "sucralosa"], []) == 4
    assert classify_nova(["papas", "aceite hidrogenado", "sal"], []) == 4
    assert classify_nova(["salsa", "almidon modificado", "emulsionante"], []) == 4


def test_nova_4_for_eight_or_more_ingredients_with_any_additive() -> None:
    matches = [
        IngredientMatch(
            text="goma xantana",
            matched=True,
            name="goma xantana",
            harm_score=10,
            category="aditivo",
        ),
    ]
    raw = [
        "harina",
        "agua",
        "sal",
        "azucar",
        "levadura",
        "ajonjoli",
        "vinagre",
        "goma xantana",
    ]
    assert classify_nova(raw, matches) == 4
