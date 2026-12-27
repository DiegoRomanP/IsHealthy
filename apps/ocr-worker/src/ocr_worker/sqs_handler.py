from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any


def handle_sqs_batch(
    event: dict[str, Any],
    processor: Callable[[dict[str, Any]], Awaitable[None]],
) -> dict[str, list[dict[str, str]]]:
    failures: list[dict[str, str]] = []
    for record in event.get("Records", ()):
        message_id = str(record.get("messageId", ""))
        try:
            payload = json.loads(str(record.get("body", "{}")))
            asyncio.run(processor(payload))
        except Exception:
            if message_id:
                failures.append({"itemIdentifier": message_id})
    return {"batchItemFailures": failures}
