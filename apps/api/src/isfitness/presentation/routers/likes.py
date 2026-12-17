"""Router likes: POST/DELETE /posts/{id}/like — ambos idempotentes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status

from isfitness.application.use_cases.like_post import LikePost
from isfitness.application.use_cases.unlike_post import UnlikePost
from isfitness.domain.entities.user import User
from isfitness.presentation.dependencies import (
    get_current_user,
    get_like_post,
    get_unlike_post,
)
from isfitness.presentation.schemas.posts import LikeResponse

router = APIRouter(tags=["likes"])


@router.post(
    "/posts/{post_id}/like", response_model=LikeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def like_post(
    post_id: str,
    current_user: User = Depends(get_current_user),
    like_post_use_case: LikePost = Depends(get_like_post),
) -> LikeResponse:
    result = await like_post_use_case.execute(
        user_id=current_user.id, post_id=post_id
    )
    return LikeResponse(
        post_id=result.post_id,
        likes_count=result.likes_count,
        liked_by_me=result.liked_by_me,
    )


@router.delete(
    "/posts/{post_id}/like", status_code=status.HTTP_204_NO_CONTENT
)
async def unlike_post(
    post_id: str,
    current_user: User = Depends(get_current_user),
    unlike_post_use_case: UnlikePost = Depends(get_unlike_post),
) -> None:
    await unlike_post_use_case.execute(
        user_id=current_user.id, post_id=post_id
    )
