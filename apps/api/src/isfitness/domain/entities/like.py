"""Entidad pura Like — un like es único por (user_id, post_id)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Like:
    user_id: str
    post_id: str
    created_at: datetime
