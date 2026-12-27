from __future__ import annotations

import time
from typing import Any

from isfitness.infrastructure.persistence.dynamodb.table import (
    ConditionalCheckFailedError,
    DynamoTableProtocol,
)


class DynamoAnalysisCache:
    def __init__(self, table: DynamoTableProtocol, clock: Any = time.time) -> None:
        self._table = table
        self._clock = clock

    async def get_fingerprint(self, image_hash: str) -> str | None:
        item = await self._table.get_item(f"CACHE#IMG#{image_hash}", "FP")
        return str(item["value"]) if item is not None else None

    async def set_fingerprint(
        self, image_hash: str, fingerprint: str, ttl_seconds: int
    ) -> None:
        await self._table.put_item(
            {
                "PK": f"CACHE#IMG#{image_hash}",
                "SK": "FP",
                "value": fingerprint,
                "ttl": int(self._clock()) + ttl_seconds,
            }
        )

    async def get_analysis(self, fingerprint: str) -> bytes | None:
        item = await self._table.get_item(f"CACHE#ANALYSIS#{fingerprint}", "DATA")
        if item is None:
            return None
        return str(item["value"]).encode("utf-8")

    async def set_analysis(
        self, fingerprint: str, payload: bytes, ttl_seconds: int
    ) -> None:
        await self._table.put_item(
            {
                "PK": f"CACHE#ANALYSIS#{fingerprint}",
                "SK": "DATA",
                "value": payload.decode("utf-8"),
                "ttl": int(self._clock()) + ttl_seconds,
            }
        )


class DynamoRateLimitStore:
    def __init__(self, table: DynamoTableProtocol, clock: Any = time.time) -> None:
        self._table = table
        self._clock = clock

    async def increment(self, key: str, ttl_seconds: int) -> int:
        updated = await self._table.update_item(
            f"RL#{key}",
            "CNT",
            add_values={"count": 1},
        )
        if updated is None:
            return 1
        if "ttl" not in updated:
            await self._table.update_item(
                f"RL#{key}",
                "CNT",
                set_values={"ttl": int(self._clock()) + ttl_seconds},
            )
        return int(updated.get("count", 1))


class DynamoIdempotencyStore:
    def __init__(self, table: DynamoTableProtocol, clock: Any = time.time) -> None:
        self._table = table
        self._clock = clock

    async def get(self, scope: str, key: str) -> bytes | None:
        item = await self._table.get_item(f"IDEM#{scope}", key)
        if item is None:
            return None
        return str(item["payload"]).encode("utf-8")

    async def save(
        self, scope: str, key: str, payload: bytes, ttl_seconds: int = 86400
    ) -> bool:
        try:
            await self._table.put_item(
                {
                    "PK": f"IDEM#{scope}",
                    "SK": key,
                    "payload": payload.decode("utf-8"),
                    "ttl": int(self._clock()) + ttl_seconds,
                },
                condition_not_exists=True,
            )
            return True
        except ConditionalCheckFailedError:
            return False


class NoOpFeedCache:
    async def version(self) -> int:
        return 0

    async def get(self, key: str) -> bytes | None:
        return None

    async def set(self, key: str, payload: bytes, ttl_seconds: int) -> None:
        return None

    async def get_page(
        self,
        version: int,
        viewer_id: str,
        cursor: str | None,
        limit: int,
        post_type: str | None = None,
    ) -> bytes | None:
        return None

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
        return None

    async def invalidate(self) -> None:
        return None
