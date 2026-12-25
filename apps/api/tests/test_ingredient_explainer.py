from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path

import pytest

from isfitness.domain.entities.claim_alert import ClaimAlert
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.knowledge.explainer import (
    explain_ingredient,
    explain_product,
    normalize_for_kb,
)
from isfitness.domain.knowledge.loader import load_default_knowledge_base
from isfitness.domain.knowledge.models import IngredientKnowledgeEntry

_VALID_KINDS = {
    "alimento",
    "nutriente",
    "ingrediente_culinario",
    "aditivo",
    "colorante",
    "conservante",
    "edulcorante",
    "emulsionante",
    "riesgoso",
}

_VALID_ALLERGENS = {
    "gluten",
    "lacteos",
    "soya",
    "huevo",
    "mani",
    "frutos_secos",
    "pescado",
    "mariscos",
    "sesamo",
    "sulfitos",
    "tartrazina_sensibilidad",
}


def test_knowledge_base_integrity_and_size() -> None:
    kb = load_default_knowledge_base()
    assert len(kb) >= 150

    seen_names: set[str] = set()
    for entry in kb:
        assert isinstance(entry, IngredientKnowledgeEntry)
        assert entry.canonical_name
        assert entry.canonical_name not in seen_names, entry.canonical_name
        seen_names.add(entry.canonical_name)
        assert entry.kind in _VALID_KINDS, entry.canonical_name
        assert isinstance(entry.is_nutritious, bool)
        assert entry.nutritional_value.strip()
        assert entry.why_explanation.strip()
        assert entry.health_effects.strip()
        assert entry.source.strip()
        for allergen in entry.allergens:
            assert allergen in _VALID_ALLERGENS, (entry.canonical_name, allergen)
        if entry.allergens:
            assert len(entry.allergy_precautions) > 0, entry.canonical_name


def test_normalize_for_kb_maps_sin_and_ins_to_e_codes() -> None:
    assert normalize_for_kb("SIN 407") == "e407"
    assert normalize_for_kb("INS 339(ii)") == "e339 ii"
    assert normalize_for_kb("E-102") == "e102"
    assert normalize_for_kb("Ácido Fosfórico (E 338)") == "acido fosforico e338"
    assert normalize_for_kb("SIN 214") == "e214"


def test_leche_gloria_explanation_allergens_and_additives() -> None:
    kb = load_default_knowledge_base()
    result = explain_product(
        product_id="prod-gloria",
        product_name="Leche Evaporada Gloria",
        raw_ingredients=[
            "Leche cruda",
            "Leche concentrada",
            "Grasa anhidra de leche",
            "Lecitina de soya",
            "Carragenina (SIN 407)",
            "Fosfato disódico (SIN 339)",
            "Vitaminas A, C y D",
        ],
        nutrition=NutritionPerServing(
            serving_size="100 ml",
            calories_kcal=Decimal("130"),
            sugars_g=Decimal("9"),
            added_sugars_g=Decimal("0"),
            sodium_mg=Decimal("110"),
            saturated_fat_g=Decimal("4.5"),
            fiber_g=Decimal("0"),
            protein_g=Decimal("6.5"),
        ),
        kb=kb,
    )

    allergen_codes = {a.allergen for a in result.allergen_alerts}
    assert "lacteos" in allergen_codes
    assert "soya" in allergen_codes

    positives_text = " ".join(result.positive_factors).lower()
    assert "proteína" in positives_text or "calcio" in positives_text

    by_raw = {item.raw_name: item for item in result.ingredient_explanations}
    assert by_raw["Carragenina (SIN 407)"].known is True
    assert by_raw["Carragenina (SIN 407)"].canonical_name == "carragenina"
    assert by_raw["Fosfato disódico (SIN 339)"].known is True
    assert by_raw["Fosfato disódico (SIN 339)"].canonical_name == "fosfato disodico"
    assert "soya" in by_raw["Lecitina de soya"].allergens


def test_rellenitas_explanation_allergens_and_risky_ingredients() -> None:
    kb = load_default_knowledge_base()
    result = explain_product(
        product_id="prod-rellenitas",
        product_name="Galletas Rellenitas",
        raw_ingredients=[
            "Harina de trigo fortificada",
            "Azúcar",
            "Grasa vegetal",
            "Azúcar invertido",
            "Suero de leche",
            "Sal",
            "Bicarbonato de sodio",
            "Bicarbonato de amonio",
            "Lecitina de soya",
            "Tartracina (E102)",
        ],
        kb=kb,
    )

    allergen_codes = {a.allergen for a in result.allergen_alerts}
    assert {"gluten", "lacteos", "soya", "tartrazina_sensibilidad"}.issubset(
        allergen_codes
    )

    canonical_names = {item.canonical_name for item in result.ingredient_explanations}
    assert "harina de trigo fortificada" in canonical_names
    assert "azucar invertido" in canonical_names
    assert "tartrazina" in canonical_names
    assert result.is_nutritious_verdict in ("moderado", "poco_nutritivo")
    assert len(result.negative_factors) >= 2


def test_cocacola_verdict_is_poco_nutritivo() -> None:
    kb = load_default_knowledge_base()
    result = explain_product(
        product_id="prod-coca",
        product_name="Coca-Cola Sabor Original",
        raw_ingredients=[
            "Agua carbonatada",
            "Jarabe de alta fructosa",
            "Color caramelo clase IV (E150d)",
            "Ácido fosfórico (E338)",
            "Cafeína",
            "Sucralosa (E955)",
        ],
        nutrition=NutritionPerServing(
            serving_size="250 ml",
            calories_kcal=Decimal("105"),
            sugars_g=Decimal("26"),
            added_sugars_g=Decimal("26"),
            sodium_mg=Decimal("25"),
            saturated_fat_g=Decimal("0"),
            fiber_g=Decimal("0"),
            protein_g=Decimal("0"),
        ),
        claim_alerts=[
            ClaimAlert(
                code="HIGH_SUGAR_VS_LIGHT",
                severity="high",
                claim_detected="Refrescante",
                evidence=("Jarabe de alta fructosa", "26 g de azúcar"),
                explanation="Contiene alto nivel de azúcares añadidos.",
            )
        ],
        nova_group=4,
        kb=kb,
    )

    assert result.is_nutritious_verdict == "poco_nutritivo"
    by_canonical = {
        item.canonical_name: item
        for item in result.ingredient_explanations
        if item.canonical_name is not None
    }
    assert "jarabe de alta fructosa" in by_canonical
    assert "caramelo clase iv" in by_canonical
    assert "acido fosforico" in by_canonical
    assert "sucralosa" in by_canonical
    assert result.negative_factors


def test_healthy_whole_grain_product_is_nutritivo() -> None:
    kb = load_default_knowledge_base()
    result = explain_product(
        product_id="prod-avena",
        product_name="Mix de Avena Integral y Almendras",
        raw_ingredients=[
            "Avena integral",
            "Almendras",
            "Semillas de chía",
            "Nueces",
            "Cacao puro",
        ],
        nutrition=NutritionPerServing(
            serving_size="45 g",
            calories_kcal=Decimal("190"),
            sugars_g=Decimal("1"),
            added_sugars_g=Decimal("0"),
            sodium_mg=Decimal("10"),
            saturated_fat_g=Decimal("1.0"),
            fiber_g=Decimal("6.5"),
            protein_g=Decimal("9.0"),
        ),
        nova_group=1,
        kb=kb,
    )

    assert result.is_nutritious_verdict == "nutritivo"
    assert len(result.positive_factors) >= 2
    assert result.summary.strip()


def test_unknown_chemical_codes_use_deterministic_class_fallback() -> None:
    kb = load_default_knowledge_base()

    sin_214 = explain_ingredient("SIN 214", kb)
    assert sin_214.known is False
    assert sin_214.kind == "conservante"
    assert sin_214.is_nutritious is False
    assert "e214" in (sin_214.canonical_name or "")

    e472b = explain_ingredient("E472b", kb)
    assert e472b.known is False
    assert e472b.kind == "emulsionante"
    assert e472b.is_nutritious is False
    assert "e472b" in (e472b.canonical_name or "")

    mystery = explain_ingredient("Extracto botánico raro xyz", kb)
    assert mystery.known is False
    assert mystery.is_nutritious is None
    assert mystery.why_explanation.strip()


def test_loader_supports_extra_json_override(tmp_path: Path) -> None:
    extra_file = tmp_path / "extra_kb.json"
    extra_file.write_text(
        json.dumps(
            [
                {
                    "canonical_name": "superalga experimental",
                    "aliases": ["alga xp"],
                    "kind": "alimento",
                    "is_nutritious": True,
                    "nutritional_value": "Alta en minerales.",
                    "why_explanation": "Alimento de prueba para extensión local.",
                    "allergens": [],
                    "allergy_precautions": [],
                    "health_effects": "Sin efectos adversos conocidos.",
                    "source": "test_fixture",
                }
            ]
        ),
        encoding="utf-8",
    )
    kb = load_default_knowledge_base(extra_path=extra_file)
    explained = explain_ingredient("alga xp", kb)
    assert explained.known is True
    assert explained.canonical_name == "superalga experimental"
