"""Schemas compartidos — espejo exacto de .docs/backend/api.md §3.

Las fechas se serializan ISO 8601 UTC con sufijo `Z` (.docs/backend/api.md §1).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, PlainSerializer


def _iso_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


ISODateTime = Annotated[datetime, PlainSerializer(_iso_z, return_type=str)]


class UserRefSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    username: str


class UserSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    email: EmailStr
    username: str
    created_at: ISODateTime
