"""Puerto FeedCache — cache-aside del feed (Redis en producción).

El contrato es deliberadamente opaco en bytes para que el dominio no
dependa de los DTOs de application: el caso de uso serializa la página.
La invalidación es un bump de versión de clave (`invalidate`).
"""
from __future__ import annotations

from typing import Protocol


class FeedCache(Protocol):
    async def version(self) -> int: ...

    async def get(self, key: str) -> bytes | None: ...

    async def set(self, key: str, payload: bytes, ttl_seconds: int) -> None: ...

    async def invalidate(self) -> None:
        """Bump de versión: las claves viejas dejan de consultarse."""
        ...


class AnalysisCache(Protocol):
    """Cache de análisis: huella de imagen → id de producto.

    Evita re-extraer (y re-puntuar) una foto ya analizada: el hit devuelve
    el producto almacenado sin llamar al extractor. Degradación silenciosa
    en la implementación Redis: sin Redis, cada op es no-op/None.
    """

    async def get_product_id(self, image_hash: str) -> str | None: ...

    async def set_product_id(self, image_hash: str, product_id: str, ttl_seconds: int) -> None: ...
