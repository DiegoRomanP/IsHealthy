"""Schemas de comments (docs/api.md §7)."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from isfitness.presentation.schemas.common import ISODateTime, UserRefSchema


class CreateCommentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=1000)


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
