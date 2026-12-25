"""Schemas de comments (.docs/backend/api.md §7)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

from isfitness.presentation.schemas.common import ISODateTime, UserRefSchema


class CreateCommentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=1000)

    @field_validator("content", mode="before")
    @classmethod
    def _strip_content(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("El contenido no puede estar vacío")
        return value


class CommentSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    post_id: str
    user: UserRefSchema
    content: str
    created_at: ISODateTime


class CommentResponse(BaseModel):
    comment: CommentSchema


class CommentsResponse(BaseModel):
    comments: list[CommentSchema]
    next_cursor: str | None
