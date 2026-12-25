from __future__ import annotations

import redis.asyncio as aioredis

from isfitness.infrastructure.cache.redis_client import get_redis_client

_VERSION_KEY = "feed:version"


def build_feed_cache_key(
    version: int,
    viewer_id: str,
    cursor: str | None,
    limit: int,
    post_type: str | None = None,
) -> str:
    return (
        f"feed:v{version}:viewer={viewer_id}"
        f":type={post_type or 'all'}"
        f":cursor={cursor or ''}:limit={limit}"
    )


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

    async def get_page(
        self,
        version: int,
        viewer_id: str,
        cursor: str | None,
        limit: int,
        post_type: str | None = None,
    ) -> bytes | None:
        key = build_feed_cache_key(version, viewer_id, cursor, limit, post_type)
        return await self.get(key)

    async def set_page(
        self,
        version: int,
        viewer_id: str,
        cursor: str | None,
        limit: int,
        payload: bytes,
        ttl_seconds: int,
        post_type: str | None = None,
    ) -> None:
        key = build_feed_cache_key(version, viewer_id, cursor, limit, post_type)
        await self.set(key, payload, ttl_seconds)

    async def invalidate(self) -> None:
        try:
            await self._client.incr(_VERSION_KEY)
        except Exception:
            pass
