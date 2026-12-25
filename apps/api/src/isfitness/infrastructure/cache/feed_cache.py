"""RedisFeedCache: cache-aside del feed con degradación segura.

Si Redis no está disponible en runtime, cada operación falla en silencio:
`get` → None (sin cache), `version` → 0, `invalidate` → no-op. La API
sigue funcionando contra PostgreSQL sin romperse.
"""
from __future__ import annotations

import redis.asyncio as aioredis

from isfitness.infrastructure.cache.redis_client import get_redis_client

_VERSION_KEY = "feed:version"


class RedisFeedCache:
    def __init__(
        self,
        redis_url: str,
        *,
        client: aioredis.Redis | None = None,
    ) -> None:
        self._client = client or get_redis_client(redis_url)

    async def version(self) -> int:
        try:
            return int(await self._client.get(_VERSION_KEY) or 0)
        except Exception:
            return 0

    async def get(self, key: str) -> bytes | None:
        try:
            return await self._client.get(key)
        except Exception:
            return None

    async def set(self, key: str, payload: bytes, ttl_seconds: int) -> None:
        try:
            await self._client.set(key, payload, ex=ttl_seconds)
        except Exception:
            pass

    async def invalidate(self) -> None:
        """Bump de versión: las claves con la versión vieja dejan de leerse."""
        try:
            await self._client.incr(_VERSION_KEY)
        except Exception:
            pass
