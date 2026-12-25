"""RedisAnalysisCache — cache de análisis en Redis con degradación silenciosa.

Dos claves por análisis:

- `analysis:image:{sha256_imagen}` → fingerprint: evita re-extraer una foto
  exacta ya procesada (sin llamar a Gemini).
- `analysis:{fingerprint}` → JSON de AnalysisDTO: evita el SELECT + UPDATE
  síncrono en PostgreSQL en hits de la misma huella (TTL 7 días).

Sin Redis, get → None y set → no-op; la API sigue funcionando.
"""
from __future__ import annotations

import redis.asyncio as aioredis

from isfitness.infrastructure.cache.redis_client import get_redis_client

_IMAGE_PREFIX = "analysis:image:"
_ANALYSIS_PREFIX = "analysis:"


class RedisAnalysisCache:
    def __init__(
        self,
        redis_url: str,
        *,
        client: aioredis.Redis | None = None,
    ) -> None:
        self._client = client or get_redis_client(redis_url)

    async def get_fingerprint(self, image_hash: str) -> str | None:
        try:
            value = await self._client.get(_IMAGE_PREFIX + image_hash)
        except Exception:
            return None
        if value is None:
            return None
        return value.decode() if isinstance(value, bytes) else str(value)

    async def set_fingerprint(
        self, image_hash: str, fingerprint: str, ttl_seconds: int
    ) -> None:
        try:
            await self._client.set(
                _IMAGE_PREFIX + image_hash, fingerprint, ex=ttl_seconds
            )
        except Exception:
            pass

    async def get_analysis(self, fingerprint: str) -> bytes | None:
        try:
            value = await self._client.get(_ANALYSIS_PREFIX + fingerprint)
        except Exception:
            return None
        if value is None:
            return None
        return value if isinstance(value, bytes) else str(value).encode("utf-8")

    async def set_analysis(
        self, fingerprint: str, payload: bytes, ttl_seconds: int
    ) -> None:
        try:
            await self._client.set(
                _ANALYSIS_PREFIX + fingerprint, payload, ex=ttl_seconds
            )
        except Exception:
            pass
