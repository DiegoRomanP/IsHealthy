"""RedisAnalysisCache — huella de imagen → id de producto (cache de análisis).

Mismo patrón de degradación silenciosa que RedisFeedCache: sin Redis,
get → None (sin cache) y set → no-op. La API sigue funcionando.
"""
from __future__ import annotations

import redis.asyncio as aioredis

_KEY_PREFIX = "analysis:image:"


class RedisAnalysisCache:
    def __init__(self, redis_url: str) -> None:
        # Lazy: from_url no conecta hasta la primera operación.
        self._client = aioredis.from_url(redis_url, decode_responses=True)

    async def get_product_id(self, image_hash: str) -> str | None:
        try:
            value = await self._client.get(_KEY_PREFIX + image_hash)
            return value.decode() if isinstance(value, bytes) else value
        except Exception:
            return None

    async def set_product_id(
        self, image_hash: str, product_id: str, ttl_seconds: int
    ) -> None:
        try:
            await self._client.set(_KEY_PREFIX + image_hash, product_id, ex=ttl_seconds)
        except Exception:
            pass
