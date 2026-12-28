from __future__ import annotations

import io
import logging
import os
from collections.abc import Callable
from typing import Any
from urllib.parse import unquote_plus

from PIL import Image, ImageOps, UnidentifiedImageError

logger = logging.getLogger(__name__)

Image.MAX_IMAGE_PIXELS = 16_000_000

MAX_INPUT_BYTES = 8 * 1024 * 1024
THUMB_MAX_SIDE = 400
THUMB_QUALITY = 75
FULL_MAX_SIDE = 1200
FULL_QUALITY = 82

StatusUpdater = Callable[[str, str], None]


def _default_status_updater() -> StatusUpdater | None:
    table_name = os.environ.get("DYNAMODB_TABLE", "").strip()
    if not table_name:
        return None
    import boto3

    ddb = boto3.client("dynamodb")

    def _update(image_id: str, status: str) -> None:
        ddb.update_item(
            TableName=table_name,
            Key={"PK": {"S": f"MEDIA#{image_id}"}, "SK": {"S": "META"}},
            UpdateExpression="SET #s = :status",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":status": {"S": status}},
        )

    return _update


def _delete_pending(s3_client: Any, bucket: str, key: str) -> None:
    try:
        s3_client.delete_object(Bucket=bucket, Key=key)
    except Exception as exc:
        logger.warning("Failed deleting pending object key=%s error=%s", key, exc)


def render_webp_variant(data: bytes, max_side: int, quality: int) -> bytes:
    with Image.open(io.BytesIO(data)) as img:
        normalized = ImageOps.exif_transpose(img).convert("RGB")
        normalized.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        normalized.save(out, format="WEBP", quality=quality, method=4)
        return out.getvalue()


def process_s3_object(
    s3_client: Any,
    bucket: str,
    key: str,
    *,
    status_updater: StatusUpdater | None = None,
) -> tuple[str, str] | None:
    if not key.startswith("uploads/pending/"):
        return None
    image_id = key.rsplit("/", 1)[-1].split(".", 1)[0]
    resp = s3_client.get_object(Bucket=bucket, Key=key)
    raw = resp["Body"].read()
    try:
        if len(raw) > MAX_INPUT_BYTES:
            raise ValueError(f"Input exceeds max size of {MAX_INPUT_BYTES} bytes")
        full_bytes = render_webp_variant(raw, FULL_MAX_SIDE, FULL_QUALITY)
        thumb_bytes = render_webp_variant(raw, THUMB_MAX_SIDE, THUMB_QUALITY)
    except (Image.DecompressionBombError, UnidentifiedImageError, ValueError) as exc:
        logger.warning("Rejected pending media key=%s error=%s", key, exc)
        _delete_pending(s3_client, bucket, key)
        if status_updater is not None:
            status_updater(image_id, "failed")
        return None
    full_key = f"media/full/{image_id}.webp"
    thumb_key = f"media/thumb/{image_id}.webp"
    s3_client.put_object(
        Bucket=bucket,
        Key=full_key,
        Body=full_bytes,
        ContentType="image/webp",
        CacheControl="public, max-age=31536000, immutable",
    )
    s3_client.put_object(
        Bucket=bucket,
        Key=thumb_key,
        Body=thumb_bytes,
        ContentType="image/webp",
        CacheControl="public, max-age=31536000, immutable",
    )
    _delete_pending(s3_client, bucket, key)
    if status_updater is not None:
        status_updater(image_id, "ready")
    return full_key, thumb_key


def handler(
    event: dict[str, Any],
    _context: Any = None,
    *,
    s3_client: Any = None,
    status_updater: StatusUpdater | None = None,
) -> dict[str, Any]:
    if s3_client is None:
        import boto3

        s3_client = boto3.client("s3")
    if status_updater is None:
        status_updater = _default_status_updater()
    processed: list[dict[str, str]] = []
    for record in event.get("Records", ()):
        s3_info = record.get("s3", {})
        bucket = s3_info.get("bucket", {}).get("name", "")
        key = unquote_plus(str(s3_info.get("object", {}).get("key", "")))
        if not bucket or not key:
            continue
        result = process_s3_object(
            s3_client, bucket, key, status_updater=status_updater
        )
        if result is not None:
            processed.append({"full_key": result[0], "thumb_key": result[1]})
    return {"processed": processed}
