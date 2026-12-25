from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from isfitness.infrastructure.knowledge.off_taxonomy_importer import (
    OpenFoodFactsTaxonomyCollector,
    merge_into_kb,
    parse_off_taxonomy_entries,
)


def test_parse_off_additives_prefers_spanish_and_captures_allergens() -> None:
    payload: dict[str, object] = {
        "en:e214": {
            "name": {
                "es": "Etil parabeno",
                "en": "Ethyl p-hydroxybenzoate",
            },
            "efsa_evaluation_overexposure_risk": {
                "en": "en:high",
            },
            "parents": ["en:e2xx"],
        },
        "en:e322": {
            "name": {
                "en": "Lecithin",
            },
            "allergens": ["en:soybeans"],
        },
    }

    parsed = parse_off_taxonomy_entries("additives", payload)
    assert len(parsed) == 2

    by_name = {entry["canonical_name"]: entry for entry in parsed}
    assert "etil parabeno" in by_name
    e214 = by_name["etil parabeno"]
    assert "e214" in e214["aliases"]
    assert e214["kind"] == "conservante"
    assert "alto" in str(e214["health_effects"]).lower() or "efsa" in str(
        e214["health_effects"]
    ).lower()

    assert "lecithin" in by_name
    e322 = by_name["lecithin"]
    assert "soya" in e322["allergens"]
    assert e322["source"] == "open_food_facts_odbl"


def test_parse_off_ingredients_and_allergens() -> None:
    ingredients_payload: dict[str, object] = {
        "en:amaranth": {
            "name": {"es": "Amaranto", "en": "Amaranth"},
        }
    }
    parsed_ing = parse_off_taxonomy_entries("ingredients", ingredients_payload)
    assert len(parsed_ing) == 1
    assert parsed_ing[0]["canonical_name"] == "amaranto"
    assert parsed_ing[0]["kind"] == "alimento"

    allergens_payload: dict[str, object] = {
        "en:sesame-seeds": {
            "name": {"es": "Semillas de sésamo", "en": "Sesame seeds"},
        }
    }
    parsed_all = parse_off_taxonomy_entries("allergens", allergens_payload)
    assert len(parsed_all) == 1
    assert "sesamo" in parsed_all[0]["allergens"]


def test_merge_into_kb_preserves_curated_entries() -> None:
    curated: list[dict[str, object]] = [
        {
            "canonical_name": "tartrazina",
            "aliases": ["e102", "tartracina"],
            "kind": "colorante",
            "is_nutritious": False,
            "nutritional_value": "Sin aporte nutricional.",
            "why_explanation": "Curada localmente.",
            "allergens": ["tartrazina_sensibilidad"],
            "allergy_precautions": ["Evitar en personas sensibles."],
            "health_effects": "Posible sensibilidad.",
            "source": "curated_efsa_codex",
        }
    ]
    imported: list[dict[str, object]] = [
        {
            "canonical_name": "tartrazina",
            "aliases": ["e102"],
            "kind": "aditivo",
            "is_nutritious": False,
            "nutritional_value": "Otro texto.",
            "why_explanation": "Importado.",
            "allergens": [],
            "allergy_precautions": [],
            "health_effects": "Otro efecto.",
            "source": "open_food_facts_odbl",
        },
        {
            "canonical_name": "amaranto",
            "aliases": ["amaranth"],
            "kind": "alimento",
            "is_nutritious": True,
            "nutritional_value": "Aporta proteína vegetal.",
            "why_explanation": "Pseudocereal nutritivo.",
            "allergens": [],
            "allergy_precautions": [],
            "health_effects": "Generalmente seguro.",
            "source": "open_food_facts_odbl",
        },
    ]

    merged = merge_into_kb(curated, imported)
    assert len(merged) == 2
    assert merged[0]["why_explanation"] == "Curada localmente."
    assert merged[1]["canonical_name"] == "amaranto"


@pytest.mark.asyncio
async def test_collector_fetches_taxonomies_and_saves_merged_file(
    tmp_path: Path,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/additives.json"):
            return httpx.Response(
                200,
                json={
                    "en:e214": {
                        "name": {"es": "Etil parabeno"},
                    }
                },
            )
        if request.url.path.endswith("/ingredients.json"):
            return httpx.Response(
                200,
                json={
                    "en:chia-seeds": {
                        "name": {"es": "Semillas de chía nueva"},
                    }
                },
            )
        if request.url.path.endswith("/allergens.json"):
            return httpx.Response(
                200,
                json={
                    "en:mustard": {
                        "name": {"es": "Mostaza"},
                    }
                },
            )
        return httpx.Response(404)

    output_path = tmp_path / "merged_kb.json"
    collector = OpenFoodFactsTaxonomyCollector(
        transport=httpx.MockTransport(handler),
    )
    saved = await collector.collect_and_save(output_path)

    assert saved == output_path
    assert output_path.exists()
    data = json.loads(output_path.read_text(encoding="utf-8"))
    names = {row["canonical_name"] for row in data}
    assert "tartrazina" in names
    assert "etil parabeno" in names
    assert "semillas de chia nueva" in names
    assert "mostaza" in names
