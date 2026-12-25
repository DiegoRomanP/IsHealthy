from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from isfitness.application.use_cases.get_feed import GetFeed
from isfitness.presentation.dependencies import get_get_feed, get_token_user_id
from isfitness.presentation.mappers import post_to_schema
from isfitness.presentation.schemas.posts import FeedResponse, PostTypeLiteral

router = APIRouter(tags=["feed"])


@router.get("/feed", response_model=FeedResponse)
async def feed(
    post_type: PostTypeLiteral | None = Query(default=None),
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=50),
    user_id: str = Depends(get_token_user_id),
    get_feed: GetFeed = Depends(get_get_feed),
) -> FeedResponse:
    page = await get_feed.execute(
        viewer_id=user_id, cursor=cursor, limit=limit, post_type=post_type
    )
    return FeedResponse(
        posts=[post_to_schema(dto) for dto in page.posts],
        next_cursor=page.next_cursor,
    )
