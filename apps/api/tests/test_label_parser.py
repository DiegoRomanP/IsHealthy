from __future__ import annotations

from decimal import Decimal

from isfitness.domain.ports.vision_pipeline import OcrLine
from isfitness.domain.scoring.label_parser import parse_ocr_label


def _line(text: str, confidence: float = 0.9) -> OcrLine:
    return OcrLine(text=text, confidence=confidence, bbox=(0, 0, 100, 20))


def test_parse_spanish_label_with_front_lines_and_allergen_stripping() -> None:
    front = [_line("Avena Integral Premium", 0.95), _line("Quaker", 0.91)]
    back = [
        _line("Ingredientes: harina de trigo (gluten, niacina), aceite vegetal", 0.88),
        _line("(palma, antioxidante), sal. Contiene: gluten, soya.", 0.86),
        _line("Información Nutricional", 0.92),
        _line("Porción: 40 g", 0.90),
        _line("Energía: 150 kcal", 0.91),
        _line("Azúcares totales: 4,5 g", 0.89),
        _line("Azúcares añadidos: 2,0 g", 0.87),
        _line("Sodio: 120 mg", 0.93),
        _line("Grasas saturadas: 1,2 g", 0.90),
        _line("Fibra dietética: 3,8 g", 0.89),
        _line("Proteína: 5,2 g", 0.94),
    ]
    result = parse_ocr_label(back, front_lines=front)

    assert result.name == "Avena Integral Premium"
    assert result.brand == "Quaker"
    assert result.front_claims == ("integral",)
    assert result.ingredients == (
        "harina de trigo (gluten, niacina)",
        "aceite vegetal (palma, antioxidante)",
        "sal",
    )
    assert result.nutrition.serving_size == "40 g"
    assert result.nutrition.calories_kcal == Decimal("150")
    assert result.nutrition.sugars_g == Decimal("4.5")
    assert result.nutrition.added_sugars_g == Decimal("2.0")
    assert result.nutrition.sodium_mg == Decimal("120")
    assert result.nutrition.saturated_fat_g == Decimal("1.2")
    assert result.nutrition.fiber_g == Decimal("3.8")
    assert result.nutrition.protein_g == Decimal("5.2")
    assert result.recognition_source == "ocr_fast"
    assert result.ocr_confidence is not None
    assert 0.89 <= result.ocr_confidence <= 0.91


def test_parse_english_nutrition_facts_label() -> None:
    lines = [
        _line("Protein Crunch Bar"),
        _line("FitCo"),
        _line("Nutrition Facts"),
        _line("Serving size: 30g"),
        _line("Calories 210"),
        _line("Saturated Fat 2.5 g"),
        _line("Sodium 180 mg"),
        _line("Dietary Fiber 4 g"),
        _line("Total Sugars 8 g"),
        _line("Includes 5 g Added Sugars"),
        _line("Protein 10 g"),
        _line("Ingredients: oats, whey protein (milk), cocoa; salt. Allergens: milk."),
    ]
    result = parse_ocr_label(lines)

    assert result.name == "Protein Crunch Bar"
    assert result.brand == "FitCo"
    assert result.front_claims == ("alto_en_proteina",)
    assert result.ingredients == ("oats", "whey protein (milk)", "cocoa", "salt")
    assert result.nutrition.serving_size == "30 g"
    assert result.nutrition.calories_kcal == Decimal("210")
    assert result.nutrition.saturated_fat_g == Decimal("2.5")
    assert result.nutrition.sodium_mg == Decimal("180")
    assert result.nutrition.fiber_g == Decimal("4")
    assert result.nutrition.sugars_g == Decimal("8")
    assert result.nutrition.added_sugars_g == Decimal("5")
    assert result.nutrition.protein_g == Decimal("10")


def test_parse_per_100g_scales_to_serving_size_with_round_half_up() -> None:
    lines = [
        _line("Galleta Light"),
        _line("Información nutricional por 100 g"),
        _line("Porción: 35 g"),
        _line("Valor energético: 840 kJ / 201 kcal"),
        _line("Azúcares: 15,0 g"),
        _line("Azúcares añadidos: 10,0 g"),
        _line("Grasas saturadas: 3,0 g"),
        _line("Fibra: 5,0 g"),
        _line("Proteína: 7,0 g"),
        _line("Sodio: 300 mg"),
    ]
    result = parse_ocr_label(lines)

    assert result.nutrition.serving_size == "35 g"
    assert result.nutrition.calories_kcal == Decimal("70.4")
    assert result.nutrition.sugars_g == Decimal("5.3")
    assert result.nutrition.added_sugars_g == Decimal("3.5")
    assert result.nutrition.saturated_fat_g == Decimal("1.1")
    assert result.nutrition.fiber_g == Decimal("1.8")
    assert result.nutrition.protein_g == Decimal("2.5")
    assert result.nutrition.sodium_mg == Decimal("105.0")


def test_parse_per_100ml_without_serving_size_keeps_values_unscaled() -> None:
    lines = [
        _line("Bebida Vegetal"),
        _line("Nutrition facts per 100 ml"),
        _line("Calories 45 kcal"),
        _line("Sugars 3.2 g"),
        _line("Protein 1.1 g"),
    ]
    result = parse_ocr_label(lines)

    assert result.nutrition.serving_size == "100 ml"
    assert result.nutrition.calories_kcal == Decimal("45")
    assert result.nutrition.sugars_g == Decimal("3.2")
    assert result.nutrition.protein_g == Decimal("1.1")


def test_parse_converts_salt_grams_to_sodium_mg() -> None:
    lines = [
        _line("Pan Artesanal"),
        _line("Porción: 50 g"),
        _line("Sal: 1,5 g"),
    ]
    result = parse_ocr_label(lines)

    assert result.nutrition.sodium_mg == Decimal("600.0")


def test_parse_prefers_explicit_sodium_over_salt() -> None:
    lines = [
        _line("Pan Integral"),
        _line("Sodio: 210 mg"),
        _line("Sal: 1,5 g"),
    ]
    result = parse_ocr_label(lines)

    assert result.nutrition.sodium_mg == Decimal("210")


def test_parse_nested_parentheses_and_hyphenated_wrapped_ingredients() -> None:
    lines = [
        _line("Ingredientes: chocolate (azúcar, pasta de cacao (cacao,"),
        _line("lecitina de soya)), malto-"),
        _line("dextrina, sal. Puede contener: nueces."),
        _line("Información Nutricional"),
        _line("Calorías: 180 kcal"),
    ]
    result = parse_ocr_label(lines)

    assert result.ingredients == (
        "chocolate (azúcar, pasta de cacao (cacao, lecitina de soya))",
        "maltodextrina",
        "sal",
    )
    assert result.nutrition.calories_kcal == Decimal("180")


def test_parse_empty_lines_returns_safe_defaults() -> None:
    result = parse_ocr_label([])

    assert result.name == ""
    assert result.brand is None
    assert result.ingredients == ()
    assert result.front_claims == ()
    assert result.ocr_confidence is None
    assert result.recognition_source == "ocr_fast"
    assert result.nutrition.calories_kcal is None
    assert result.nutrition.sodium_mg is None


def test_parse_clamps_ocr_confidence_to_unit_interval() -> None:
    high = parse_ocr_label([_line("Arroz", 1.4), _line("Integral", 1.2)])
    low = parse_ocr_label([_line("Arroz", -0.5)])

    assert high.ocr_confidence == 1.0
    assert low.ocr_confidence == 0.0


def test_parse_handles_split_nutrient_label_and_value_lines() -> None:
    lines = [
        _line("Yogur Natural"),
        _line("Información Nutricional"),
        _line("Porción: 125 g"),
        _line("Sodio"),
        _line("75 mg"),
        _line("Proteína"),
        _line("6,5 g"),
        _line("Fibra"),
        _line("0 g"),
    ]
    result = parse_ocr_label(lines)

    assert result.nutrition.serving_size == "125 g"
    assert result.nutrition.sodium_mg == Decimal("75")
    assert result.nutrition.protein_g == Decimal("6.5")
    assert result.nutrition.fiber_g == Decimal("0")


def test_parse_skips_weight_line_when_inferring_brand() -> None:
    front = [_line("Granola Natural"), _line("500 g")]
    result = parse_ocr_label([], front_lines=front)

    assert result.name == "Granola Natural"
    assert result.brand is None
    assert result.front_claims == ("natural",)


def test_parse_leche_gloria_multicolumn_vertical_table() -> None:
    lines = [
        _line("Informacion nutricional"),
        _line("Tamao de Porción: 100g para 200 mL diluido."),
        _line("100 mL"),
        _line("100 g"),
        _line("%RD"),
        _line("Energia (kcal/kJ)"),
        _line("131/546"),
        _line("Grasa saturada (g)"),
        _line("2.4"),
        _line("4.8"),
        _line("24%"),
        _line("Sodio (mg)"),
        _line("65"),
        _line("131"),
        _line("7%"),
        _line("Azúcares totales (g)"),
        _line("0"),
        _line("0"),
        _line("Azúcares añadidos (g)"),
        _line("0"),
        _line("0"),
        _line("Proteinas (g)"),
        _line("3.0"),
        _line("6.0"),
        _line("12%"),
        _line("Ingredientes: leche fluida, fosfato disodico (SIN 339(ii)), carragenano (SIN 407)."),
        _line("Hecho en Peru"),
    ]
    result = parse_ocr_label(lines)

    assert result.name == "Producto escaneado (reverso)"
    assert result.brand is None
    assert result.nutrition.serving_size == "100 g"
    assert result.nutrition.calories_kcal == Decimal("131")
    assert result.nutrition.saturated_fat_g == Decimal("4.8")
    assert result.nutrition.sodium_mg == Decimal("131")
    assert result.nutrition.sugars_g == Decimal("0")
    assert result.nutrition.added_sugars_g == Decimal("0")
    assert result.nutrition.protein_g == Decimal("6.0")
    assert result.ingredients == (
        "leche fluida",
        "fosfato disodico (SIN 339(ii))",
        "carragenano (SIN 407)",
    )


def test_parse_rellenitas_clipped_header_and_bilingual_stop() -> None:
    lines = [
        _line("NUTRICION/NUTRITION FACTS"),
        _line("Porciones/Servings"),
        _line("Cantidades por porcion"),
        _line(": harina de trigo fortificada, azucar, grasa vegetal, sal,"),
        _line("emulsionante (lecitina de soya), colorante caramelo clase IV."),
        _line("INGREDIENTS: enriched wheat flour, sugar, vegetable fat."),
        _line("CONSERVAR en lugar fresco y seco."),
    ]
    result = parse_ocr_label(lines)

    assert result.name == "Producto escaneado (reverso)"
    assert result.ingredients == (
        "harina de trigo fortificada",
        "azucar",
        "grasa vegetal",
        "sal",
        "emulsionante (lecitina de soya)",
        "colorante caramelo clase IV",
    )


def test_parse_clipped_ingredient_line_by_anchor_words_and_latam_stop_markers() -> None:
    lines = [
        _line("DECLARACIÓN NUTRIMENTAL"),
        _line("harina de trigo, azucar, grasa vegetal, sal, emulsionante, colorante"),
        _line("ELABORADO EN Colombia. D.R. © 2026 Marca"),
    ]
    result = parse_ocr_label(lines)

    assert result.name == "Producto escaneado (reverso)"
    assert result.ingredients == (
        "harina de trigo",
        "azucar",
        "grasa vegetal",
        "sal",
        "emulsionante",
        "colorante",
    )


def test_parse_latam_stop_markers_trim_inline_tail() -> None:
    cases = [
        ("Ingredientes: avena, sal. COMPOSICIÓN CENTESIMAL: proteina", ("avena", "sal")),
        ("Ingredientes: avena, sal. INFORMACIÓN AL CONSUMIDOR 0800", ("avena", "sal")),
        ("Ingredientes: avena, sal. CONSUMIR antes de", ("avena", "sal")),
        ("Ingredientes: avena, sal. BEST BEFORE 2027", ("avena", "sal")),
        ("Ingredientes: avena, sal. BEST BEF 2027", ("avena", "sal")),
        ("Ingredientes: avena, sal. D.R. Marca", ("avena", "sal")),
        ("Ingredientes: avena, sal © Marca", ("avena", "sal")),
        ("Ingredientes: avena, sal. CONSERVAR en lugar seco", ("avena", "sal")),
        ("Ingredientes: avena, sal. HECHO EN Mexico", ("avena", "sal")),
        ("Ingredientes: avena, sal. ELABORADO EN Peru", ("avena", "sal")),
        ("Ingredientes: avena, sal. DECLARACIÓN NUTRIMENTAL", ("avena", "sal")),
    ]
    for raw, expected in cases:
        assert parse_ocr_label([_line(raw)]).ingredients == expected


def test_parse_coca_cola_nom051_inline_middot_and_ocr_o_zero() -> None:
    lines = [
        _line("Nueva mezcla de edulcorantes"),
        _line("POR 100 ml: CONTENIDO ENERGÉTICO 30 kcal · PROTEÍNAS O g · GRASAS SATURADAS O g"),
        _line("FIBRA DIETÉTICA O g • AZÚCARES AÑADIDOS 7.5 g • SODIO 15 mg"),
        _line("Ingredientes: agua carbonatada, azucar, colorante caramelo IV. D.R. © Coca"),
    ]
    result = parse_ocr_label(lines)

    assert result.name == "Producto escaneado (reverso)"
    assert result.nutrition.serving_size == "100 ml"
    assert result.nutrition.calories_kcal == Decimal("30")
    assert result.nutrition.protein_g == Decimal("0")
    assert result.nutrition.saturated_fat_g == Decimal("0")
    assert result.nutrition.fiber_g == Decimal("0")
    assert result.nutrition.added_sugars_g == Decimal("7.5")
    assert result.nutrition.sodium_mg == Decimal("15")
    assert result.ingredients == (
        "agua carbonatada",
        "azucar",
        "colorante caramelo IV",
    )


def test_parse_single_line_energy_kcal_kj_slash_and_single_column_default() -> None:
    lines = [
        _line("Leche Entera"),
        _line("100 mL"),
        _line("100 g"),
        _line("Energia (kcal/kJ) 131/546"),
        _line("Grasa saturada (g)"),
        _line("2.4"),
        _line("4.8"),
        _line("24%"),
    ]
    result = parse_ocr_label(lines)

    assert result.name == "Leche Entera"
    assert result.nutrition.calories_kcal == Decimal("131")
    assert result.nutrition.saturated_fat_g == Decimal("2.4")


def test_parse_skips_boilerplate_name_and_keeps_real_name_if_present() -> None:
    lines = [
        _line("Informacion"),
        _line("Nutricional"),
        _line("Galletas Clasicas"),
        _line("Ingredientes: harina de trigo, sal"),
    ]
    result = parse_ocr_label(lines)

    assert result.name == "Galletas Clasicas"
    assert result.brand is None
