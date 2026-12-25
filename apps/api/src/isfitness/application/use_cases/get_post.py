from __future__ import annotations

from isfitness.application.dtos import PostDTO
from isfitness.application.errors import NotFoundError
from isfitness.application.mappers import build_post_dto
from isfitness.domain.ports.repositories import (
    CommentRepository,
    LikeRepository,
    PostRepository,
    ProductRepository,
    UserRepository,
)


class GetPost:
    def __init__(
        self,
        posts: PostRepository,
        users: UserRepository,
        comments: CommentRepository,
        likes: LikeRepository,
        products: ProductRepository,
    ) -> None:
        self._posts = posts
        self._users = users
        self._comments = comments
        self._likes = likes
        self._products = products

    async def execute(self, viewer_id: str, post_id: str) -> PostDTO:
        post = await self._posts.get(post_id)
        if post is None:
            raise NotFoundError("Post no encontrado")
        author = await self._users.get_by_id(post.user_id)
        product = (
            await self._products.get(post.product_id) if post.product_id else None
        )
        alternative_product = (
            await self._products.get(post.alternative_product_id)
            if post.alternative_product_id
            else None
        )
        comments_count = (await self._comments.count_by_posts([post.id])).get(post.id, 0)
        likes_count = (await self._likes.count_by_posts([post.id])).get(post.id, 0)
        liked_by_me = post.id in await self._likes.liked_post_ids(viewer_id, [post.id])
        return build_post_dto(
            post=post,
            author=author,
            product=product,
            comments_count=comments_count,
            likes_count=likes_count,
            liked_by_me=liked_by_me,
            alternative_product=alternative_product,
        )
