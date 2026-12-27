from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from isfitness.domain.entities.ingredient import Ingredient

_CATALOG_PATH = (
    Path(__file__).resolve().parents[1] / "knowledge" / "static_ingredients.json"
)


@lru_cache
def load_static_ingredients(path: Path = _CATALOG_PATH) -> tuple[Ingredient, ...]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return tuple(
        Ingredient(
            id=item["id"],
            name=item["name"],
            aliases=tuple(item.get("aliases", ())),
            category=item["category"],
            harm_score=int(item["harm_score"]),
            description=item.get("description", ""),
            source=item.get("source", ""),
        )
        for item in raw
    )


class StaticIngredientRepository:
    def __init__(self, path: Path = _CATALOG_PATH) -> None:
        self._path = path

    async def list_all(self) -> list[Ingredient]:
        return list(load_static_ingredients(self._path))
