"""Schemas de imágenes (.docs/backend/api.md §11)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ImageUploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_id: str
    url: str


class PresignImageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content_type: str = Field(pattern=r"^image/(jpeg|png|webp)$")
    size_bytes: int = Field(gt=0, le=8 * 1024 * 1024)


class PresignImageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    image_id: str
    upload_url: str
    expires_in: int
    public_url: str
    thumb_url: str
