"""Cache en memoria con TTL corto para `IngredientRepository.list_all()`.

La tabla `ingredients` es un dataset versionado de solo lectura en runtime;
cachearla evita un SELECT por cada análisis nuevo. El TTL acota el desfase
si se despliega un seed actualizado.
"""
from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

from isfitness.domain.entities.ingredient import Ingredient
from isfitness.domain.ports.repositories import IngredientRepository


class IngredientTableCache:
    def __init__(
        self,
        ttl_seconds: float = 300.0,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._rows: list[Ingredient] | None = None
        self._expires_at = 0.0

    async def get_or_load(
        self, loader: Callable[[], Awaitable[list[Ingredient]]]
    ) -> list[Ingredient]:
        now = self._clock()
        if self._rows is not None and now < self._expires_at:
            return list(self._rows)
        rows = await loader()
        self._rows = list(rows)
        self._expires_at = now + self._ttl
        return list(rows)

    def clear(self) -> None:
        self._rows = None
        self._expires_at = 0.0


class CachedIngredientRepository:
    """Adaptador que combina un repo por petición con la cache compartida."""

    def __init__(self, inner: IngredientRepository, cache: IngredientTableCache) -> None:
        self._inner = inner
        self._cache = cache

    async def list_all(self) -> list[Ingredient]:
        return await self._cache.get_or_load(self._inner.list_all)
