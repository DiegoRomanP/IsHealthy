"""CreateComment: comenta un post existente (201/404)."""
from __future__ import annotations

from isfitness.application.dtos import CommentDTO
from isfitness.application.errors import NotFoundError
from isfitness.application.mappers import build_comment_dto
from isfitness.domain.entities.comment import Comment
from isfitness.domain.entities.user import UserRef
from isfitness.domain.ids import new_id
from isfitness.domain.ports.cache import FeedCache
from isfitness.domain.ports.clock import Clock
from isfitness.domain.ports.repositories import CommentRepository, PostRepository


class CreateComment:
    def __init__(
        self,
        posts: PostRepository,
        comments: CommentRepository,
        feed_cache: FeedCache,
        clock: Clock,
    ) -> None:
        self._posts = posts
        self._comments = comments
        self._feed_cache = feed_cache
        self._clock = clock

    async def execute(self, actor: UserRef, post_id: str, content: str) -> CommentDTO:
        if await self._posts.get(post_id) is None:
            raise NotFoundError("Post no encontrado")
        comment = await self._comments.add(
            Comment(
                id=new_id(),
                post_id=post_id,
                user_id=actor.id,
                content=content,
                created_at=self._clock.now(),
            )
        )
        await self._feed_cache.invalidate()
        return build_comment_dto(comment, author=actor)
