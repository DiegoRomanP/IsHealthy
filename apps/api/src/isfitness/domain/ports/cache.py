"""Puertos de cache (Redis en producción; adaptadores fake en tests).

`FeedCache` es deliberadamente opaco en bytes para que el dominio no dependa
de los DTOs de application: el caso de uso serializa la página y la
invalidación es un bump de versión de clave (`invalidate`).

`AnalysisCache` mantiene dos mapas con degradación silenciosa:
- fingerprint de la tabla de ingredientes → id de producto ...
- y el análisis completo serializado por huella de producto. El caso de uso
  serializa/deserializa el DTO; el puerto no conoce clases de application.
"""
from __future__ import annotations

from typing import Protocol


class FeedCache(Protocol):
    async def version(self) -> int: ...

    async def get(self, key: str) -> bytes | None: ...

    async def set(self, key: str, payload: bytes, ttl_seconds: int) -> None: ...

    async def get_page(
        self,
        version: int,
        viewer_id: str,
        cursor: str | None,
        limit: int,
        post_type: str | None = None,
    ) -> bytes | None: ...

    async def set_page(
        self,
        version: int,
        viewer_id: str,
        cursor: str | None,
        limit: int,
        payload: bytes,
        ttl_seconds: int,
        post_type: str | None = None,
    ) -> None: ...

    async def invalidate(self) -> None:
        ...


class AnalysisCache(Protocol):
    """Cache de análisis de dos niveles.

    - `analysis:image:{sha256_imagen}` → fingerprint: evita re-extraer una
      foto exacta.
    - `analysis:{fingerprint}` → payload JSON del análisis: evita consultar
      y actualizar PostgreSQL en cache hits.

    Sin Redis, get → None y set → no-op.
    """

    async def get_fingerprint(self, image_hash: str) -> str | None: ...

    async def set_fingerprint(
        self, image_hash: str, fingerprint: str, ttl_seconds: int
    ) -> None: ...

    async def get_analysis(self, fingerprint: str) -> bytes | None: ...

    async def set_analysis(
        self, fingerprint: str, payload: bytes, ttl_seconds: int
    ) -> None: ...
