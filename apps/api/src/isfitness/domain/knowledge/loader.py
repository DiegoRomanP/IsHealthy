from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from isfitness.domain.knowledge.models import IngredientKnowledgeEntry

_DEFAULT_KB_PATH = Path(__file__).resolve().with_name("ingredients_kb.json")


def _parse_entry(raw: dict[str, object]) -> IngredientKnowledgeEntry:
    aliases_raw = raw.get("aliases", [])
    allergens_raw = raw.get("allergens", [])
    precautions_raw = raw.get("allergy_precautions", [])
    return IngredientKnowledgeEntry(
        canonical_name=str(raw["canonical_name"]).strip(),
        aliases=tuple(str(item).strip() for item in aliases_raw)
        if isinstance(aliases_raw, list)
        else (),
        kind=str(raw["kind"]).strip(),
        is_nutritious=bool(raw["is_nutritious"]),
        nutritional_value=str(raw["nutritional_value"]).strip(),
        why_explanation=str(raw["why_explanation"]).strip(),
        allergens=tuple(str(item).strip() for item in allergens_raw)
        if isinstance(allergens_raw, list)
        else (),
        allergy_precautions=tuple(str(item).strip() for item in precautions_raw)
        if isinstance(precautions_raw, list)
        else (),
        health_effects=str(raw["health_effects"]).strip(),
        source=str(raw["source"]).strip(),
    )


@lru_cache(maxsize=1)
def _load_cached_default() -> tuple[IngredientKnowledgeEntry, ...]:
    data = json.loads(_DEFAULT_KB_PATH.read_text(encoding="utf-8"))
    return tuple(_parse_entry(item) for item in data if isinstance(item, dict))


def load_default_knowledge_base(
    extra_path: Path | None = None,
) -> tuple[IngredientKnowledgeEntry, ...]:
    base = _load_cached_default()
    if extra_path is None:
        return base
    extra_data = json.loads(extra_path.read_text(encoding="utf-8"))
    seen = {entry.canonical_name for entry in base}
    merged = list(base)
    for item in extra_data:
        if not isinstance(item, dict):
            continue
        entry = _parse_entry(item)
        if entry.canonical_name not in seen:
            seen.add(entry.canonical_name)
            merged.append(entry)
    return tuple(merged)
