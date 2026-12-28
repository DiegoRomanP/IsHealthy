"""LikePost: idempotente (unique user+post) → {post_id, likes_count, liked_by_me}."""
from __future__ import annotations

from isfitness.application.dtos import LikeResult
from isfitness.application.errors import NotFoundError
from isfitness.domain.ports.cache import FeedCache
from isfitness.domain.entities.like import Like
from isfitness.domain.ports.clock import Clock
from isfitness.domain.ports.repositories import LikeRepository, PostRepository


class LikePost:
    def __init__(
        self,
        posts: PostRepository,
        likes: LikeRepository,
        feed_cache: FeedCache,
        clock: Clock,
        *,
        invalidate_feed: bool = True,
    ) -> None:
        self._posts = posts
        self._likes = likes
        self._feed_cache = feed_cache
        self._clock = clock
        self._invalidate_feed = invalidate_feed

    async def execute(self, user_id: str, post_id: str) -> LikeResult:
        if await self._posts.get(post_id) is None:
            raise NotFoundError("Post no encontrado")
        await self._likes.add(
            Like(user_id=user_id, post_id=post_id, created_at=self._clock.now())
        )
        if self._invalidate_feed:
            await self._feed_cache.invalidate()
        likes_count = await self._likes.count_by_post(post_id)
        return LikeResult(post_id=post_id, likes_count=likes_count, liked_by_me=True)
