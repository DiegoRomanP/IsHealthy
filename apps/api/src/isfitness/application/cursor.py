"""Cursor opaco de paginación keyset (.docs/backend/api.md §1).

Formato: base64url(json {"created_at": "<ISO 8601 UTC con Z>", "id": "..."}),
clave (created_at DESC, id DESC). Nunca se usa OFFSET.
"""
from __future__ import annotations

import base64
import json
from datetime import datetime, timezone

from isfitness.application.errors import InvalidCursorError


def encode_cursor(created_at: datetime, entity_id: str) -> str:
    iso = created_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    raw = json.dumps({"created_at": iso, "id": entity_id}, separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        data = json.loads(raw)
        created_at = datetime.fromisoformat(
            str(data["created_at"]).replace("Z", "+00:00")
        )
        if created_at.tzinfo is None:
            raise ValueError("created_at sin zona horaria")
        return created_at.astimezone(timezone.utc), str(data["id"])
    except (KeyError, ValueError, TypeError, UnicodeError, json.JSONDecodeError) as exc:
        raise InvalidCursorError("Cursor inválido") from exc
