"""DeletePost: solo el autor puede borrar (204; 403/404 si no).

Invalida el cache del feed tras el borrado.
"""
from __future__ import annotations

from isfitness.application.errors import ForbiddenError, NotFoundError
from isfitness.domain.ports.cache import FeedCache
from isfitness.domain.ports.repositories import PostRepository


class DeletePost:
    def __init__(self, posts: PostRepository, feed_cache: FeedCache) -> None:
        self._posts = posts
        self._feed_cache = feed_cache

    async def execute(self, user_id: str, post_id: str) -> None:
        post = await self._posts.get(post_id)
        if post is None:
            raise NotFoundError("Post no encontrado")
        if post.user_id != user_id:
            raise ForbiddenError("Solo el autor puede borrar el post")
        await self._posts.delete(post)
        await self._feed_cache.invalidate()
