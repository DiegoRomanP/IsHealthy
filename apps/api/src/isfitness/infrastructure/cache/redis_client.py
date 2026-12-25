"""Pool Redis compartido por URL (feed, análisis y rate limit).

`from_url` es perezoso: no abre conexiones hasta la primera operación.
Se usa `decode_responses=False` para compartir el cliente entre caches que
trabajan con bytes y operaciones de contadores.
"""
from __future__ import annotations

from functools import lru_cache

import redis.asyncio as aioredis


@lru_cache(maxsize=8)
def get_redis_client(redis_url: str) -> aioredis.Redis:
    return aioredis.from_url(redis_url, decode_responses=False)
