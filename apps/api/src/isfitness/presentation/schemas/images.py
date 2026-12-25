"""Schemas de imágenes (.docs/backend/api.md §11)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ImageUploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_id: str
    url: str
