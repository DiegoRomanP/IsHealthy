from __future__ import annotations

from decimal import Decimal

from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.scoring.claims_auditor import audit_claims, extract_front_claims
from isfitness.domain.scoring.matching import IngredientMatch


def test_extract_front_claims_detects_spanish_and_english_variants() -> None:
    claims = extract_front_claims(
        "Pan Integral Artisan 100% Natural",
        "Zero Sugar · Sin Conservantes · Light · High Protein · Organic",
    )
    assert claims == (
        "alto_en_proteina",
        "artesanal",
        "integral",
        "light",
        "natural",
        "organico",
        "sin_azucar",
        "sin_conservantes",
    )


def test_extract_front_claims_is_unique_sorted_and_handles_accents() -> None:
    claims = extract_front_claims(
        "Galleta Integral de Grano Entero",
        "Sin Azúcares Añadidos, 0% azúcar, orgánico, bajo en calorías",
    )
    assert claims == ("integral", "light", "organico", "sin_azucar")


def test_extract_front_claims_returns_empty_for_plain_product() -> None:
    assert extract_front_claims("Agua mineral", "Botella 500 ml") == ()


def test_misleading_whole_grain_for_refined_white_rice_with_caramel_e150d() -> None:
    matches = [
        IngredientMatch(
            text="colorante caramelo E150d",
            matched=True,
            name="caramelo amonico sulfito",
            harm_score=55,
            category="aditivo",
        ),
        IngredientMatch(
            text="benzoato de sodio",
            matched=True,
            name="benzoato de sodio",
            harm_score=50,
            category="aditivo",
        ),
    ]
    alerts = audit_claims(
        name="Arroz integral",
        front_claims=("integral",),
        raw_ingredients=(
            "arroz blanco pulido",
            "colorante caramelo E150d",
            "benzoato de sodio",
        ),
        matches=matches,
        nutrition=NutritionPerServing(fiber_g=Decimal("1.0")),
        score=35,
    )
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.code == "MISLEADING_WHOLE_GRAIN"
    assert alert.severity == "high"
    assert alert.claim_detected == "integral"
    assert any("arroz blanco" in item.lower() for item in alert.evidence)
    assert any("e150d" in item.lower() for item in alert.evidence)
    assert any("benzoato" in item.lower() for item in alert.evidence)
    assert any("1.0" in item for item in alert.evidence)


def test_legitimate_whole_grain_rice_produces_no_alert() -> None:
    alerts = audit_claims(
        name="Arroz integral",
        front_claims=("integral",),
        raw_ingredients=("arroz integral",),
        matches=[],
        nutrition=NutritionPerServing(
            fiber_g=Decimal("3.5"),
            protein_g=Decimal("7.5"),
            sodium_mg=Decimal("5"),
            sugars_g=Decimal("0.5"),
        ),
        score=70,
    )
    assert alerts == ()


def test_whole_grain_triggers_on_enriched_wheat_flour_even_with_high_fiber() -> None:
    alerts = audit_claims(
        name="Pan de molde",
        front_claims=("grano entero",),
        raw_ingredients=("harina de trigo enriquecida", "agua", "sal"),
        matches=[],
        nutrition=NutritionPerServing(fiber_g=Decimal("4.0")),
        score=60,
    )
    assert [a.code for a in alerts] == ["MISLEADING_WHOLE_GRAIN"]


def test_whole_grain_does_not_flag_integral_flour_as_refined() -> None:
    alerts = audit_claims(
        name="Pan integral",
        front_claims=("integral",),
        raw_ingredients=("harina de trigo integral", "agua", "levadura"),
        matches=[],
        nutrition=NutritionPerServing(fiber_g=Decimal("3.0")),
        score=65,
    )
    assert alerts == ()


def test_whole_grain_triggers_on_low_fiber_alone() -> None:
    alerts = audit_claims(
        name="Cereal integral",
        front_claims=("integral",),
        raw_ingredients=("avena integral", "agua"),
        matches=[],
        nutrition=NutritionPerServing(fiber_g=Decimal("2.4")),
        score=55,
    )
    assert [a.code for a in alerts] == ["MISLEADING_WHOLE_GRAIN"]


def test_whole_grain_detected_from_product_name_without_front_claims() -> None:
    alerts = audit_claims(
        name="Arroz Integral Express",
        front_claims=(),
        raw_ingredients=("arroz blanco", "sal"),
        matches=[],
        nutrition=NutritionPerServing(fiber_g=Decimal("0.8")),
        score=40,
    )
    assert [a.code for a in alerts] == ["MISLEADING_WHOLE_GRAIN"]


def test_misleading_sugar_free_with_hidden_sugars_and_sweeteners() -> None:
    alerts = audit_claims(
        name="Barra Sin Azúcar",
        front_claims=("sin_azucar",),
        raw_ingredients=("avena", "maltodextrina", "dextrosa", "sucralosa", "E950"),
        matches=[],
        nutrition=NutritionPerServing(added_sugars_g=Decimal("0.0")),
        score=48,
    )
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.code == "MISLEADING_SUGAR_FREE"
    assert alert.severity == "high"
    assert "maltodextrina" in alert.evidence
    assert "dextrosa" in alert.evidence
    assert "sucralosa" in alert.evidence
    assert "E950" in alert.evidence


def test_misleading_sugar_free_triggers_on_added_sugars_above_half_gram() -> None:
    alerts = audit_claims(
        name="Bebida zero sugar",
        front_claims=("sin_azucar",),
        raw_ingredients=("agua", "limon"),
        matches=[],
        nutrition=NutritionPerServing(added_sugars_g=Decimal("0.6")),
        score=60,
    )
    assert [a.code for a in alerts] == ["MISLEADING_SUGAR_FREE"]


def test_legitimate_sugar_free_with_half_gram_or_less_no_alert() -> None:
    alerts = audit_claims(
        name="Agua con gas sin azúcar",
        front_claims=("sin_azucar",),
        raw_ingredients=("agua carbonatada", "limon natural"),
        matches=[],
        nutrition=NutritionPerServing(
            added_sugars_g=Decimal("0.5"),
            sugars_g=Decimal("1.0"),
        ),
        score=70,
    )
    assert alerts == ()


def test_misleading_natural_claim_with_e_number_and_artificial_flavor() -> None:
    alerts = audit_claims(
        name="Jugo 100% Natural",
        front_claims=("natural",),
        raw_ingredients=("agua", "pulpa de mango", "E-211", "saborizante artificial"),
        matches=[],
        nutrition=NutritionPerServing(),
        score=45,
    )
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.code == "MISLEADING_NATURAL_CLAIM"
    assert alert.severity == "high"
    assert alert.claim_detected == "natural"
    assert "E-211" in alert.evidence
    assert "saborizante artificial" in alert.evidence


def test_misleading_natural_claim_for_sin_conservantes_with_additive_match() -> None:
    matches = [
        IngredientMatch(
            text="sorbato de potasio",
            matched=True,
            name="potasio sorbato",
            harm_score=30,
            category="aditivo",
        ),
    ]
    alerts = audit_claims(
        name="Salsa artesanal",
        front_claims=("sin_conservantes",),
        raw_ingredients=("tomate", "sal", "sorbato de potasio"),
        matches=matches,
        nutrition=NutritionPerServing(),
        score=55,
    )
    assert len(alerts) == 1
    assert alerts[0].code == "MISLEADING_NATURAL_CLAIM"
    assert alerts[0].severity == "high"
    assert alerts[0].claim_detected == "sin_conservantes"


def test_legitimate_natural_product_produces_no_alert() -> None:
    matches = [
        IngredientMatch(
            text="sal",
            matched=True,
            name="sal",
            harm_score=0,
            category="nutriente",
        ),
    ]
    alerts = audit_claims(
        name="Crema de maní natural",
        front_claims=("natural", "sin_conservantes"),
        raw_ingredients=("mani tostado", "sal"),
        matches=matches,
        nutrition=NutritionPerServing(sodium_mg=Decimal("60")),
        score=70,
    )
    assert alerts == ()


def test_misleading_health_halo_on_light_claim_with_high_sodium_and_low_score() -> None:
    alerts = audit_claims(
        name="Sopa Light",
        front_claims=("light",),
        raw_ingredients=("agua", "verduras", "sal"),
        matches=[],
        nutrition=NutritionPerServing(
            sodium_mg=Decimal("650"),
            saturated_fat_g=Decimal("3.5"),
            sugars_g=Decimal("12"),
        ),
        score=38,
    )
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.code == "MISLEADING_HEALTH_HALO"
    assert alert.severity == "medium"
    assert alert.claim_detected == "light"
    assert len(alert.evidence) == 4


def test_legitimate_light_product_produces_no_alert() -> None:
    alerts = audit_claims(
        name="Yogur light",
        front_claims=("light",),
        raw_ingredients=("leche descremada", "cultivos lacticos"),
        matches=[],
        nutrition=NutritionPerServing(
            sodium_mg=Decimal("80"),
            saturated_fat_g=Decimal("0.5"),
            sugars_g=Decimal("4.0"),
        ),
        score=65,
    )
    assert alerts == ()


def test_misleading_high_protein_with_low_protein_and_excess_sugar() -> None:
    alerts = audit_claims(
        name="Cereal Alto en Proteína",
        front_claims=("alto_en_proteina",),
        raw_ingredients=("avena", "azucar"),
        matches=[],
        nutrition=NutritionPerServing(
            protein_g=Decimal("6.0"),
            sugars_g=Decimal("14.0"),
        ),
        score=42,
    )
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.code == "MISLEADING_HIGH_PROTEIN"
    assert alert.severity == "medium"
    assert alert.claim_detected == "alto_en_proteina"
    assert len(alert.evidence) == 2


def test_legitimate_high_protein_product_produces_no_alert() -> None:
    alerts = audit_claims(
        name="Yogur Griego High Protein",
        front_claims=("alto_en_proteina",),
        raw_ingredients=("leche", "fermentos"),
        matches=[],
        nutrition=NutritionPerServing(
            protein_g=Decimal("15.0"),
            sugars_g=Decimal("4.0"),
        ),
        score=70,
    )
    assert alerts == ()


def test_audit_claims_orders_high_before_medium_then_code_asc_and_deduplicates() -> None:
    matches = [
        IngredientMatch(
            text="E150d",
            matched=True,
            name="caramelo amonico",
            harm_score=55,
            category="aditivo",
        ),
    ]
    alerts = audit_claims(
        name="Barra Integral Light Natural High Protein Sin Azúcar",
        front_claims=("light", "alto_en_proteina", "sin_azucar", "natural", "integral", "artesanal"),
        raw_ingredients=("harina refinada", "maltodextrina", "E150d"),
        matches=matches,
        nutrition=NutritionPerServing(
            fiber_g=Decimal("1.0"),
            protein_g=Decimal("4.0"),
            added_sugars_g=Decimal("5.0"),
            sodium_mg=Decimal("500"),
        ),
        score=20,
    )
    assert [(a.severity, a.code) for a in alerts] == [
        ("high", "MISLEADING_NATURAL_CLAIM"),
        ("high", "MISLEADING_SUGAR_FREE"),
        ("high", "MISLEADING_WHOLE_GRAIN"),
        ("medium", "MISLEADING_HEALTH_HALO"),
        ("medium", "MISLEADING_HIGH_PROTEIN"),
    ]


def test_extract_front_claims_detects_spanish_plurals() -> None:
    claims = extract_front_claims(
        "Galletas 100% Naturales y Tostadas Integrales",
        "Panes Artesanales y Cereales Orgánicos",
    )
    assert claims == ("artesanal", "integral", "natural", "organico")


def test_misleading_natural_claim_for_plural_naturales_with_bht_and_e102() -> None:
    matches = [
        IngredientMatch(
            text="BHT",
            matched=True,
            name="bht",
            harm_score=75,
            category="aditivo",
        ),
        IngredientMatch(
            text="tartrazina E102",
            matched=True,
            name="tartrazina",
            harm_score=70,
            category="aditivo",
        ),
    ]
    alerts = audit_claims(
        name="Galletas 100% Naturales",
        front_claims=(),
        raw_ingredients=("harina de trigo", "azucar", "BHT", "tartrazina E102"),
        matches=matches,
        nutrition=NutritionPerServing(),
        score=30,
    )
    assert len(alerts) == 1
    assert alerts[0].code == "MISLEADING_NATURAL_CLAIM"
    assert alerts[0].severity == "high"
    assert alerts[0].claim_detected == "natural"
    assert any("bht" in item.lower() for item in alerts[0].evidence)
    assert any("e102" in item.lower() for item in alerts[0].evidence)


def test_misleading_whole_grain_for_plural_integrales_with_refined_flour() -> None:
    alerts = audit_claims(
        name="Tostadas Integrales",
        front_claims=(),
        raw_ingredients=("harina de trigo refinada", "agua", "sal"),
        matches=[],
        nutrition=NutritionPerServing(fiber_g=Decimal("1.5")),
        score=45,
    )
    assert len(alerts) == 1
    assert alerts[0].code == "MISLEADING_WHOLE_GRAIN"
    assert alerts[0].severity == "high"
    assert alerts[0].claim_detected == "integral"
    assert any("harina de trigo refinada" in item.lower() for item in alerts[0].evidence)


def test_misleading_natural_claim_for_plural_artesanales_with_synthetic_additive() -> None:
    matches = [
        IngredientMatch(
            text="propionato de calcio",
            matched=True,
            name="propionato de calcio",
            harm_score=40,
            category="aditivo",
        ),
    ]
    alerts = audit_claims(
        name="Panes Artesanales",
        front_claims=(),
        raw_ingredients=("harina de trigo", "agua", "propionato de calcio", "E-282"),
        matches=matches,
        nutrition=NutritionPerServing(),
        score=50,
    )
    assert len(alerts) == 1
    assert alerts[0].code == "MISLEADING_NATURAL_CLAIM"
    assert alerts[0].severity == "high"
    assert alerts[0].claim_detected == "artesanal"
    assert any("propionato de calcio" in item.lower() for item in alerts[0].evidence)
    assert "E-282" in alerts[0].evidence
