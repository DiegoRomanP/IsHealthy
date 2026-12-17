"""LikePost: idempotente (unique user+post) → {post_id, likes_count, liked_by_me}."""
from __future__ import annotations

from isfitness.application.dtos import LikeResult
from isfitness.application.errors import NotFoundError
from isfitness.domain.entities.like import Like
from isfitness.domain.ports.clock import Clock
from isfitness.domain.ports.repositories import LikeRepository, PostRepository


class LikePost:
    def __init__(
        self, posts: PostRepository, likes: LikeRepository, clock: Clock
    ) -> None:
        self._posts = posts
        self._likes = likes
        self._clock = clock

    async def execute(self, user_id: str, post_id: str) -> LikeResult:
        if await self._posts.get(post_id) is None:
            raise NotFoundError("Post no encontrado")
        await self._likes.add(
            Like(user_id=user_id, post_id=post_id, created_at=self._clock.now())
        )
        likes_count = await self._likes.count_by_post(post_id)
        return LikeResult(post_id=post_id, likes_count=likes_count, liked_by_me=True)
