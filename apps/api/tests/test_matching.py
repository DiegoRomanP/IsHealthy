"""Matching de ingredientes: normalización, aliases, contigüidad, desempates.

.docs/backend/scoring.md §5: nivel 1 exacto (name/alias), nivel 2 tokens contiguos,
desempate harm DESC → name ASC, sin match → matched=False sin penalización.
"""
from __future__ import annotations

from isfitness.domain.entities.ingredient import Ingredient
from isfitness.domain.scoring.matching import (
    match_ingredients,
    match_one,
)
from isfitness.domain.scoring.normalization import normalize_text
from tests.table import make_table


def test_normalize_quita_acentos_mayusculas_y_puntuacion():
    assert normalize_text("Jarabe de Maíz HFCS!") == "jarabe de maiz hfcs"
    assert normalize_text("  AZÚCAR   anadida ") == "azucar anadida"
    assert normalize_text("") == ""


def test_match_exacto_por_name():
    row = match_one("Grasa Trans", make_table())
    assert row is not None and row.name == "grasa trans"


def test_match_exacto_por_alias_con_acentos():
    row = match_one("Jarabe de Maíz de Alta Fructosa", make_table())
    assert row is not None and row.name == "jarabe de maiz alta fructosa"
    row = match_one("Azúcar", make_table())
    assert row is not None and row.name == "azucar anadida"


def test_match_por_tokens_contiguos():
    row = match_one("jarabe de maiz alta fructosa liquido", make_table())
    assert row is not None and row.name == "jarabe de maiz alta fructosa"


def test_desempate_mayor_harm_score():
    # El texto matchea ambas filas: "jarabe de maiz" (60, tokens contiguos)
    # y HFCS (85, alias exacto). Gana el de mayor harm.
    row = match_one("jarabe de maiz alta fructosa", make_table())
    assert row is not None and row.name == "jarabe de maiz alta fructosa"
    assert row.harm_score == 85


def test_desempate_alfabetico_con_harm_igual():
    # "rojo allura" y "maltodextrina" comparten harm 45; ambos aparecen como
    # tokens contiguos del texto. Empate → name alfabéticamente menor.
    row = match_one("rojo allura maltodextrina", make_table())
    assert row is not None and row.name == "maltodextrina"


def test_sin_match_devuelve_none():
    assert match_one("leche descremada", make_table()) is None
    assert match_one("lentejas", make_table()) is None


def test_fructosa_no_matchea_jarabe_de_maiz_alta_fructosa():
    # La fructosa es un monosacárido, no HFCS; el alias se retiró (0005).
    assert match_one("fructosa", make_table()) is None


def test_match_ingredients_preserva_texto_original():
    matches = match_ingredients(
        ("leche descremada", "Azúcar", "HFCS!"), make_table()
    )
    assert [m.text for m in matches] == ["leche descremada", "Azúcar", "HFCS!"]
    assert [m.matched for m in matches] == [False, True, True]
    assert matches[1].name == "azucar anadida"
    assert matches[1].category == "nutriente"
    assert matches[2].name == "jarabe de maiz alta fructosa"
    assert matches[2].harm_score == 85


def test_precedencia_estricta_exacto_gana_a_tokens_aunque_menor_harm():
    # El texto es exactamente "jarabe de maiz" (Nivel 1, harm 10) y también
    # contiene el token "maiz" (Nivel 2, harm 95). Debe ganar el Nivel 1.
    table = [
        Ingredient(id="a", name="jarabe de maiz", harm_score=10),
        Ingredient(id="b", name="maiz", harm_score=95),
    ]
    row = match_one("jarabe de maiz", table)
    assert row is not None and row.name == "jarabe de maiz"


def test_precedencia_estricta_alias_exacto_gana_a_tokens():
    table = [
        Ingredient(id="a", name="azucar", aliases=("sacarosa",), harm_score=20),
        Ingredient(id="b", name="sacarosa comun", harm_score=80),
    ]
    # "sacarosa" es alias exacto (Nivel 1) de `azucar`; además es token
    # contiguo del alias? de `sacarosa comun` no, pero validamos el exacto.
    row = match_one("sacarosa", table)
    assert row is not None and row.name == "azucar"


def test_tokens_contiguos_no_cruzan_orden():
    table = [
        Ingredient(id="a", name="maiz jarabe", harm_score=80),
        Ingredient(id="b", name="maiz", harm_score=10),
    ]
    row = match_one("jarabe de maiz", table)
    assert row is not None and row.name == "maiz"


def test_match_codex_sin_and_ins_codes_normalize_to_e_numbers():
    table = [
        Ingredient(id="ing_17", name="carragenano", aliases=("e407",), harm_score=35, category="aditivo"),
        Ingredient(id="ing_75", name="lecitina de soja", aliases=("e322",), harm_score=15, category="aditivo"),
        Ingredient(id="ing_116", name="fosfato de sodio", aliases=("e339",), harm_score=40, category="aditivo"),
        Ingredient(id="ing_29", name="caramelo de sulfito amonico", aliases=("e150d",), harm_score=60, category="riesgoso"),
    ]
    assert match_one("SIN 407", table).id == "ing_17"
    assert match_one("INS 407", table).id == "ing_17"
    assert match_one("emulsionante (SIN 322(i))", table).id == "ing_75"
    assert match_one("regulador de acidez (SIN 339(ii))", table).id == "ing_116"
    assert match_one("colorante (INS 150d)", table).id == "ing_29"


def test_sin_prefix_in_spanish_words_is_not_rewritten():
    table = [
        Ingredient(id="ing_20", name="azucar anadida", aliases=("azucar",), harm_score=0, category="nutriente"),
        Ingredient(id="ing_17", name="carragenano", aliases=("e407",), harm_score=35, category="aditivo"),
    ]
    row = match_one("sin azucar", table)
    assert row is not None and row.id == "ing_20"
    assert match_one("sin colorantes artificiales", table) is None
