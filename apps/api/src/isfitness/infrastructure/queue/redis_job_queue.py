from __future__ import annotations

import time
from collections.abc import AsyncIterator

import redis.asyncio as aioredis

from isfitness.domain.ports.job_queue import AnalysisJobPayload
from isfitness.infrastructure.cache.redis_client import get_redis_client

ANALYSIS_JOBS_STREAM = "isfitness:analysis:jobs"
_EVENT_CHANNEL_PREFIX = "analysis:job:"


def job_event_channel(job_id: str) -> str:
    return f"{_EVENT_CHANNEL_PREFIX}{job_id}"


class RedisAnalysisJobQueue:
    def __init__(
        self,
        redis_url: str,
        *,
        client: aioredis.Redis | None = None,
        timeout_seconds: float = 60.0,
    ) -> None:
        self._client = client or get_redis_client(redis_url)
        self._timeout_seconds = timeout_seconds

    async def enqueue(self, payload: AnalysisJobPayload) -> None:
        await self._client.xadd(
            ANALYSIS_JOBS_STREAM,
            {
                "job_id": payload.job_id,
                "user_id": payload.user_id,
                "image_id": payload.image_id,
                "content_type": payload.content_type,
                "barcode": payload.barcode or "",
                "force_ocr": "1" if payload.force_ocr else "0",
            },
        )

    async def publish_event(self, job_id: str, payload: bytes) -> None:
        await self._client.publish(job_event_channel(job_id), payload)

    async def subscribe_events(self, job_id: str) -> AsyncIterator[bytes]:
        channel = job_event_channel(job_id)
        pubsub = self._client.pubsub()
        deadline = time.monotonic() + self._timeout_seconds
        await pubsub.subscribe(channel)
        try:
            while time.monotonic() < deadline:
                message = await pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=0.5
                )
                if message is None or message.get("type") != "message":
                    continue
                data = message.get("data")
                if isinstance(data, bytes):
                    yield data
                elif isinstance(data, str):
                    yield data.encode("utf-8")
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()
