"""Motor de scoring: ejemplos dorados .docs/backend/scoring.md §8 + bordes.

Los tres ejemplos §8 deben reproducirse EXACTO (28, 69, 32), warnings
incluidos. Bordes: clamp 0, techo alcanzable 75, cap 40% de aditivos,
dedupe, bonus negado con harm ≥50, determinismo.
"""
from __future__ import annotations

from decimal import Decimal

from isfitness.domain.entities.health_score import Warning
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.ports.extractor import ExtractedProductData
from isfitness.domain.scoring.engine import additive_penalty, classify, score
from isfitness.domain.scoring.matching import IngredientMatch
from tests.table import make_table


def _nutrition(**fields) -> NutritionPerServing:
    """NutritionPerServing con Decimal(str(v)); lo no pasado queda None."""
    return NutritionPerServing(
        serving_size=fields.pop("serving_size", None),
        calories_kcal=_dec(fields, "calories_kcal"),
        sugars_g=_dec(fields, "sugars_g"),
        added_sugars_g=_dec(fields, "added_sugars_g"),
        sodium_mg=_dec(fields, "sodium_mg"),
        saturated_fat_g=_dec(fields, "saturated_fat_g"),
        fiber_g=_dec(fields, "fiber_g"),
        protein_g=_dec(fields, "protein_g"),
    )


def _dec(fields: dict, key: str) -> Decimal | None:
    value = fields.get(key)
    return None if value is None else Decimal(str(value))


def _extracted(
    name: str,
    brand: str,
    ingredients: tuple[str, ...],
    **nutrition_fields,
) -> ExtractedProductData:
    return ExtractedProductData(
        name=name,
        brand=brand,
        ingredients=ingredients,
        nutrition=_nutrition(**nutrition_fields),
    )


def _match(name: str, harm: int, category: str) -> IngredientMatch:
    return IngredientMatch(
        text=name, matched=True, name=name, harm_score=harm, category=category
    )


# --- Ejemplos dorados (.docs/backend/scoring.md §8) -------------------------------


async def test_ejemplo_1_barrita_es_28_exacto():
    extracted = _extracted(
        name="Barrita de cereal Crunchy",
        brand="NutriBar",
        ingredients=("jarabe de maíz de alta fructosa", "harina de trigo integral"),
        serving_size="40 g",
        calories_kcal=180,
        sugars_g="8.2",
        added_sugars_g="6.0",
        sodium_mg=210,
        saturated_fat_g="1.2",
        fiber_g="2.0",
        protein_g="3.5",
    )
    result = score(extracted, make_table())
    # 50 −5(azúcar 6.0) −5(sodio 210) +5(fibra 2.0) −17(HFCS 85×0.2) = 28
    assert result.score == 28
    assert result.classification == "no_saludable"
    assert result.warnings == (
        Warning(
            type="ingredient",
            code="JARABE_DE_MAIZ_ALTA_FRUCTOSA",
            message="Contiene jarabe de maiz alta fructosa (riesgoso).",
        ),
        Warning(
            type="nutrient",
            code="ADDED_SUGARS",
            message=(
                "Azúcares añadidos elevados: 6.0 g por porción "
                "(umbral saludable: 5 g)."
            ),
        ),
        Warning(
            type="nutrient",
            code="SODIUM",
            message=(
                "Sodio elevado: 210 mg por porción (umbral saludable: 120 mg)."
            ),
        ),
    )


async def test_ejemplo_2_lentejas_es_69_exacto():
    extracted = _extracted(
        name="Lentejas cocidas",
        brand="Legumbres del Sur",
        ingredients=("lentejas", "sal", "potasio sorbato"),
        serving_size="120 g",
        calories_kcal=150,
        sugars_g="1.0",
        added_sugars_g=None,
        sodium_mg=115,
        saturated_fat_g="0.3",
        fiber_g="7.0",
        protein_g="9.0",
    )
    result = score(extracted, make_table())
    # 50 +10(fibra) +10(proteína) +5(bonus) −6(sorbato 30×0.2) = 69
    assert result.score == 69
    assert result.classification == "moderado"
    assert result.warnings == ()


async def test_ejemplo_3_yogur_es_32_exacto():
    extracted = _extracted(
        name="Yogur fresa",
        brand="Lácteos Los Prados",
        ingredients=("leche descremada", "azúcar", "rojo allura"),
        serving_size="125 g",
        calories_kcal=110,
        sugars_g=18,
        added_sugars_g=None,
        sodium_mg=80,
        saturated_fat_g="2.5",
        fiber_g=0,
        protein_g=7,
    )
    result = score(extracted, make_table())
    # Sin added_sugars declarado → azúcares totales (18) −10;
    # sat 2.5 → −4; proteína 7 → +5; rojo allura 45×0.2=9 → 50−10−4+5−9 = 32
    assert result.score == 32
    assert result.classification == "no_saludable"
    assert result.warnings == (
        Warning(
            type="nutrient",
            code="ADDED_SUGARS",
            message=(
                "Azúcares añadidos elevados: 18 g por porción "
                "(umbral saludable: 5 g)."
            ),
        ),
        Warning(
            type="nutrient",
            code="SATURATED_FAT",
            message=(
                "Grasas saturadas elevadas: 2.5 g por porción "
                "(umbral saludable: 1.5 g)."
            ),
        ),
    )


# --- Bordes --------------------------------------------------------------


async def test_peor_caso_clampa_en_0():
    extracted = _extracted(
        name="SnExtremo",
        brand="Marca X",
        ingredients=("grasas trans", "shortening", "hfcs"),
        added_sugars_g=25,
        sodium_mg=700,
        saturated_fat_g=6,
    )
    result = score(extracted, make_table())
    # 50 −15 −15 −12 − penalty(95+90+85 = 54 → cap 40) = −32 → clamp 0
    assert result.score == 0
    assert result.classification == "no_saludable"
    codes = [w.code for w in result.warnings]
    assert codes == [
        "GRASA_TRANS",
        "ACEITE_PARCIALMENTE_HIDROGENADO",
        "JARABE_DE_MAIZ_ALTA_FRUCTOSA",
        "ADDED_SUGARS",
        "SODIUM",
        "SATURATED_FAT",
    ]


async def test_mejor_caso_techo_75():
    extracted = _extracted(
        name="Proteína pura",
        brand="Marca Y",
        ingredients=(),
        added_sugars_g=0,
        sodium_mg=0,
        saturated_fat_g=0,
        fiber_g=5,
        protein_g=10,
    )
    result = score(extracted, make_table())
    # 50 +10(fibra) +10(proteína) +5(bonus) = 75; el techo de la fórmula
    # es 75 (base 50 + máx 25), el clamp superior a 100 nunca liga.
    assert result.score == 75
    assert result.classification == "saludable"
    assert result.warnings == ()


async def test_penalty_cap_40_por_ciento():
    matches = (
        _match("grasa trans", 95, "riesgoso"),
        _match("aceite parcialmente hidrogenado", 90, "riesgoso"),
        _match("jarabe de maiz alta fructosa", 85, "riesgoso"),
    )
    # Sin cap: 19 + 18 + 17 = 54; con cap del 40% → 40.
    assert additive_penalty(matches) == Decimal(40)


async def test_penalty_dedupe_por_nombre_canonico():
    # En el flujo real ambos matches llevan el mismo name canónico de la fila
    # (el texto crudo del envase puede diferir: "hfcs" vs "jarabe de maíz …").
    twice = (
        IngredientMatch(
            text="hfcs",
            matched=True,
            name="jarabe de maiz alta fructosa",
            harm_score=85,
            category="riesgoso",
        ),
        IngredientMatch(
            text="jarabe de maíz de alta fructosa",
            matched=True,
            name="jarabe de maiz alta fructosa",
            harm_score=85,
            category="riesgoso",
        ),
    )
    # name canónico idéntico en ambos: cuenta una sola vez (85×0.2 = 17).
    assert additive_penalty(twice) == Decimal("17")

    distinct = (
        _match("hfcs", 85, "riesgoso"),
        _match("jarabe de maiz", 60, "aditivo"),
    )
    assert additive_penalty(distinct) == Decimal("29")  # 17 + 12


async def test_nutriente_no_penaliza():
    sal = (_match("sal", 0, "nutriente"),)
    assert additive_penalty(sal) == Decimal(0)


async def test_bonus_negado_con_harm_50():
    tartrazina = _extracted(
        name="Gelatina",
        brand="Marca Z",
        ingredients=("tartrazina",),
        added_sugars_g=1,
        sodium_mg=50,
        saturated_fat_g="0.5",
        fiber_g=7,
        protein_g=9,
    )
    with_colorante = score(tartrazina, make_table())
    # 50 +10 +10 −10(penalty) = 60; bonus negado por harm 50 ≥ 50.
    assert with_colorante.score == 60

    sin_aditivos = _extracted(
        name="Gelatina",
        brand="Marca Z",
        ingredients=(),
        added_sugars_g=1,
        sodium_mg=50,
        saturated_fat_g="0.5",
        fiber_g=7,
        protein_g=9,
    )
    assert score(sin_aditivos, make_table()).score == 75  # bonus concedido


async def test_determinismo_misma_entrada_mismo_score():
    extracted = _extracted(
        name="Barrita de cereal Crunchy",
        brand="NutriBar",
        ingredients=("jarabe de maíz de alta fructosa", "harina de trigo integral"),
        added_sugars_g="6.0",
        sodium_mg=210,
        saturated_fat_g="1.2",
        fiber_g="2.0",
        protein_g="3.5",
    )
    first = score(extracted, make_table())
    second = score(extracted, list(reversed(make_table())))
    assert first == second  # orden de la tabla irrelevante + función pura


def test_classify_umbral():
    assert classify(70) == "saludable"
    assert classify(100) == "saludable"
    assert classify(69) == "moderado"
    assert classify(40) == "moderado"
    assert classify(39) == "no_saludable"
    assert classify(0) == "no_saludable"
