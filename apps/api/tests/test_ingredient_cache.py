"""Cache TTL de la tabla de ingredientes (evita SELECT por análisis)."""
from __future__ import annotations

from isfitness.domain.entities.ingredient import Ingredient
from isfitness.infrastructure.cache.ingredient_cache import (
    CachedIngredientRepository,
    IngredientTableCache,
)

ROWS = [
    Ingredient(id="1", name="sal", aliases=(), category="nutriente", harm_score=0),
]


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0


class _FakeRepo:
    def __init__(self) -> None:
        self.calls = 0

    async def list_all(self) -> list[Ingredient]:
        self.calls += 1
        return list(ROWS)


async def test_cache_hit_dentro_del_ttl_y_recarga_al_expirar():
    clock = _Clock()
    repo = _FakeRepo()
    cached = CachedIngredientRepository(
        repo, IngredientTableCache(ttl_seconds=10, clock=lambda: clock.now)
    )

    first = await cached.list_all()
    second = await cached.list_all()
    assert first == second == ROWS
    assert repo.calls == 1

    clock.now = 11.0
    await cached.list_all()
    assert repo.calls == 2
