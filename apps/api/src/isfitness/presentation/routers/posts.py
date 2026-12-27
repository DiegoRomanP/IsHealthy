from __future__ import annotations

from fastapi import APIRouter, Depends, Header, status

from isfitness.application.use_cases.create_post import CreatePost
from isfitness.application.use_cases.delete_post import DeletePost
from isfitness.application.use_cases.get_post import GetPost
from isfitness.domain.entities.user import UserRef
from isfitness.presentation.dependencies import (
    get_create_post,
    get_current_user,
    get_delete_post,
    get_get_post,
    get_token_user_id,
)
from isfitness.presentation.mappers import post_to_schema
from isfitness.presentation.schemas.posts import CreatePostRequest, PostResponse

router = APIRouter(prefix="/posts", tags=["posts"])


@router.post("", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_post(
    payload: CreatePostRequest,
    current_user: UserRef = Depends(get_current_user),
    create_post: CreatePost = Depends(get_create_post),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> PostResponse:
    dto = await create_post.execute(
        current_user,
        content=payload.content,
        image_id=payload.image_id,
        product_id=payload.product_id,
        post_type=payload.post_type,
        alternative_product_id=payload.alternative_product_id,
        idempotency_key=idempotency_key,
    )
    return PostResponse(post=post_to_schema(dto))


@router.get("/{post_id}", response_model=PostResponse)
async def get_post(
    post_id: str,
    user_id: str = Depends(get_token_user_id),
    get_post_use_case: GetPost = Depends(get_get_post),
) -> PostResponse:
    dto = await get_post_use_case.execute(viewer_id=user_id, post_id=post_id)
    return PostResponse(post=post_to_schema(dto))


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(
    post_id: str,
    user_id: str = Depends(get_token_user_id),
    delete_post_use_case: DeletePost = Depends(get_delete_post),
) -> None:
    await delete_post_use_case.execute(user_id=user_id, post_id=post_id)
