"""Entidad pura Post — sin dependencias de framework."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Post:
    id: str
    user_id: str
    content: str | None
    image_id: str | None
    product_id: str | None
    created_at: datetime
    post_type: str = "discovery"
    alternative_product_id: str | None = None
    likes_count: int = 0
    comments_count: int = 0
