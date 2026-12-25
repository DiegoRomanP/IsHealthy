from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from isfitness.presentation.schemas.common import ISODateTime, UserRefSchema

PostTypeLiteral = Literal[
    "warning",
    "misleading_claim",
    "review",
    "alternative",
    "discovery",
]


class ProductRefSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    brand: str | None = None
    score: int | None = None
    classification: str | None = None


class CreatePostRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str | None = Field(default=None, max_length=2000)
    image_id: str | None = Field(default=None, max_length=25)
    product_id: str | None = Field(default=None, max_length=25)
    post_type: PostTypeLiteral = "discovery"
    alternative_product_id: str | None = Field(default=None, max_length=25)

    @field_validator("content", mode="before")
    @classmethod
    def _strip_content(cls, value: object) -> object:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("El contenido no puede estar vacío")
        return value

    @model_validator(mode="after")
    def _require_any(self) -> "CreatePostRequest":
        if not self.content and not self.image_id and not self.product_id:
            raise ValueError("El post debe incluir content, image_id o product_id")
        return self


class PostSchema(BaseModel):
    id: str
    user: UserRefSchema
    content: str | None
    image_id: str | None
    product: ProductRefSchema | None
    comments_count: int
    likes_count: int
    liked_by_me: bool
    created_at: ISODateTime
    post_type: PostTypeLiteral = "discovery"
    alternative_product: ProductRefSchema | None = None


class PostResponse(BaseModel):
    post: PostSchema


class FeedResponse(BaseModel):
    posts: list[PostSchema]
    next_cursor: str | None


class LikeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    post_id: str
    likes_count: int
    liked_by_me: bool
