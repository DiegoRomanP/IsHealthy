"""Entidad pura Comment — sin dependencias de framework."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Comment:
    id: str
    post_id: str
    user_id: str
    content: str
    created_at: datetime
