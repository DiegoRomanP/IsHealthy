"""ListComments: comentarios de un post con cursor (200/404)."""
from __future__ import annotations

from isfitness.application.cursor import decode_cursor, encode_cursor
from isfitness.application.dtos import CommentsPage
from isfitness.application.errors import NotFoundError
from isfitness.application.mappers import build_comment_dto
from isfitness.domain.ports.repositories import (
    CommentRepository,
    PostRepository,
    UserRepository,
)


class ListComments:
    def __init__(
        self,
        posts: PostRepository,
        comments: CommentRepository,
        users: UserRepository,
    ) -> None:
        self._posts = posts
        self._comments = comments
        self._users = users

    async def execute(
        self, post_id: str, cursor: str | None, limit: int
    ) -> CommentsPage:
        if await self._posts.get(post_id) is None:
            raise NotFoundError("Post no encontrado")
        key = decode_cursor(cursor) if cursor else None
        rows = await self._comments.list_by_post(post_id, key, limit + 1)
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        if page_rows:
            authors = await self._users.get_by_ids(
                list({c.user_id for c in page_rows})
            )
        else:
            authors = {}
        next_cursor = (
            encode_cursor(page_rows[-1].created_at, page_rows[-1].id)
            if has_more and page_rows
            else None
        )
        return CommentsPage(
            comments=[
                build_comment_dto(comment=c, author=authors.get(c.user_id))
                for c in page_rows
            ],
            next_cursor=next_cursor,
        )
