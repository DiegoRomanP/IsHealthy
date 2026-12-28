from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)


async def _fetch_s3_image(
    bucket: str,
    image_id: str,
    region_name: str,
) -> tuple[bytes, str]:
    import boto3

    client = boto3.client("s3", region_name=region_name)
    candidates = (
        f"media/full/{image_id}.webp",
        f"images/{image_id}",
        image_id,
    )
    last_error: Exception | None = None
    for key in candidates:
        try:
            resp = await asyncio.to_thread(client.get_object, Bucket=bucket, Key=key)
            body = await asyncio.to_thread(resp["Body"].read)
            content_type = str(resp.get("ContentType") or "image/jpeg")
            return body, content_type
        except Exception as exc:
            last_error = exc
            continue
    raise FileNotFoundError(
        f"Image '{image_id}' not found in S3 bucket '{bucket}'"
    ) from last_error


async def _run_extraction(
    image: bytes,
    content_type: str,
    *,
    ocr_mode: str,
    gemini_api_key: str,
) -> tuple[Any, str]:
    if ocr_mode == "gemini" or (gemini_api_key and ocr_mode != "free"):
        from isfitness.infrastructure.vision.gemini_client import GeminiVisionClient

        client = GeminiVisionClient(api_key=gemini_api_key)
        try:
            extracted = await client.extract(image, content_type)
        finally:
            await client.aclose()
        return extracted, "gemini"

    from isfitness.infrastructure.vision.free_ocr_adapter import FreeOcrProductExtractor

    extractor = FreeOcrProductExtractor()
    extracted = await extractor.extract(image, content_type)
    return extracted, "free_ocr"


async def _default_process_record(payload: dict[str, Any]) -> None:
    job_id = str(payload.get("job_id") or "").strip()
    image_id = str(payload.get("image_id") or "").strip()
    content_type = str(payload.get("content_type") or "image/jpeg")
    if not job_id or not image_id:
        raise ValueError("SQS payload requires non-empty job_id and image_id")

    bucket = os.environ.get("S3_BUCKET", "").strip()
    table_name = os.environ.get("DYNAMODB_TABLE", "").strip()
    region = os.environ.get("AWS_REGION", "us-east-1").strip() or "us-east-1"
    gemini_api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    ocr_mode = os.environ.get("OCR_MODE", "").strip().lower()

    if not bucket:
        raise RuntimeError("S3_BUCKET environment variable is required")

    table: Any | None = None
    if table_name:
        from isfitness.infrastructure.persistence.dynamodb.table import Boto3DynamoTable

        table = Boto3DynamoTable(table_name, region_name=region)

    started = time.monotonic()
    try:
        image_bytes, detected_ct = await _fetch_s3_image(bucket, image_id, region)
        effective_ct = content_type or detected_ct
        extracted, provider = await _run_extraction(
            image_bytes,
            effective_ct,
            ocr_mode=ocr_mode,
            gemini_api_key=gemini_api_key,
        )
        latency_ms = int((time.monotonic() - started) * 1000)
        now_iso = datetime.now(timezone.utc).isoformat()
        if table is not None:
            await table.update_item(
                f"JOB#{job_id}",
                "META",
                set_values={
                    "status": "completed",
                    "ocr_provider": provider,
                    "latency_ms": latency_ms,
                    "updated_at": now_iso,
                },
            )
        logger.info(
            "SQS analysis job completed job_id=%s provider=%s name=%s latency_ms=%d",
            job_id,
            provider,
            getattr(extracted, "name", ""),
            latency_ms,
        )
    except Exception as exc:
        now_iso = datetime.now(timezone.utc).isoformat()
        if table is not None:
            try:
                await table.update_item(
                    f"JOB#{job_id}",
                    "META",
                    set_values={
                        "status": "failed",
                        "error_code": type(exc).__name__,
                        "updated_at": now_iso,
                    },
                )
            except Exception as update_exc:
                logger.exception(
                    "Failed updating failed status for job_id=%s: %s",
                    job_id,
                    update_exc,
                )
        logger.exception("SQS analysis job failed job_id=%s: %s", job_id, exc)
        raise


def handle_sqs_batch(
    event: dict[str, Any],
    processor: Callable[[dict[str, Any]], Awaitable[None]],
) -> dict[str, list[dict[str, str]]]:
    failures: list[dict[str, str]] = []
    for record in event.get("Records", ()):
        message_id = str(record.get("messageId", ""))
        try:
            payload = json.loads(str(record.get("body", "{}")))
            if not isinstance(payload, dict):
                raise ValueError("SQS record body must be a JSON object")
            asyncio.run(processor(payload))
        except Exception as exc:
            logger.exception(
                "SQS batch record failed message_id=%s: %s",
                message_id,
                exc,
            )
            if message_id:
                failures.append({"itemIdentifier": message_id})
    return {"batchItemFailures": failures}


def lambda_handler(
    event: dict[str, Any],
    _context: Any = None,
) -> dict[str, list[dict[str, str]]]:
    return handle_sqs_batch(event, _default_process_record)
