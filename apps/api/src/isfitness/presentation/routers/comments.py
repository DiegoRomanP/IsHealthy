"""Router comments: GET/POST /posts/{id}/comments (cursor pagination)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Query, status

from isfitness.application.use_cases.create_comment import CreateComment
from isfitness.application.use_cases.list_comments import ListComments
from isfitness.domain.entities.user import UserRef
from isfitness.presentation.dependencies import (
    get_create_comment,
    get_current_user,
    get_list_comments,
    get_token_user_id,
)
from isfitness.presentation.mappers import comment_to_schema
from isfitness.presentation.schemas.comments import (
    CommentsResponse,
    CreateCommentRequest,
    CommentResponse,
)

router = APIRouter(tags=["comments"])


@router.get("/posts/{post_id}/comments", response_model=CommentsResponse)
async def list_comments(
    post_id: str,
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=50),
    _user_id: str = Depends(get_token_user_id),
    list_comments_use_case: ListComments = Depends(get_list_comments),
) -> CommentsResponse:
    page = await list_comments_use_case.execute(
        post_id=post_id, cursor=cursor, limit=limit
    )
    return CommentsResponse(
        comments=[comment_to_schema(dto) for dto in page.comments],
        next_cursor=page.next_cursor,
    )


@router.post(
    "/posts/{post_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_comment(
    post_id: str,
    payload: CreateCommentRequest,
    current_user: UserRef = Depends(get_current_user),
    create_comment_use_case: CreateComment = Depends(get_create_comment),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> CommentResponse:
    dto = await create_comment_use_case.execute(
        actor=current_user,
        post_id=post_id,
        content=payload.content,
        idempotency_key=idempotency_key,
    )
    return CommentResponse(comment=comment_to_schema(dto))
