from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any


def _decode_value(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return str(value)


def _decode_fields(raw_fields: dict[Any, Any]) -> dict[str, Any]:
    normalized = {_decode_value(k): _decode_value(v) for k, v in raw_fields.items()}
    if "payload" in normalized:
        try:
            decoded = json.loads(normalized["payload"])
            if isinstance(decoded, dict):
                return decoded
        except ValueError:
            pass
    return normalized


class AnalysisWorker:
    def __init__(
        self,
        redis_client: Any,
        handler: Callable[[dict[str, Any]], Awaitable[dict[str, Any] | None]],
        stream_name: str = "isfitness:analysis:jobs",
        consumer_group: str = "ocr-workers",
        consumer_name: str = "worker-1",
        block_ms: int = 1000,
        count: int = 10,
    ) -> None:
        self._redis = redis_client
        self._handler = handler
        self._stream_name = stream_name
        self._consumer_group = consumer_group
        self._consumer_name = consumer_name
        self._block_ms = block_ms
        self._count = count
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    async def ensure_group(self) -> None:
        try:
            await self._redis.xgroup_create(
                self._stream_name,
                self._consumer_group,
                id="0",
                mkstream=True,
            )
        except Exception as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    async def publish_progress(self, job_id: str, event: dict[str, Any]) -> None:
        channel = f"analysis:job:{job_id}"
        await self._redis.publish(channel, json.dumps(event))

    async def process_once(self) -> int:
        entries = await self._redis.xreadgroup(
            self._consumer_group,
            self._consumer_name,
            {self._stream_name: ">"},
            count=self._count,
            block=self._block_ms,
        )
        if not entries:
            return 0
        processed = 0
        for _, messages in entries:
            for raw_message_id, raw_fields in messages:
                message_id = _decode_value(raw_message_id)
                payload = _decode_fields(raw_fields)
                job_id_raw = payload.get("job_id")
                job_id = str(job_id_raw).strip() if job_id_raw else ""
                try:
                    event = await self._handler(payload)
                    if job_id and event is not None:
                        await self.publish_progress(job_id, event)
                except Exception:
                    if job_id:
                        await self.publish_progress(
                            job_id,
                            {"status": "failed", "error_code": "ocr_failed"},
                        )
                finally:
                    await self._redis.xack(
                        self._stream_name,
                        self._consumer_group,
                        message_id,
                    )
                processed += 1
        return processed

    async def run(self) -> None:
        await self.ensure_group()
        while not self._stopped:
            await self.process_once()
