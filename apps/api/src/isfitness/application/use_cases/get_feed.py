from __future__ import annotations

from isfitness.application.cursor import decode_cursor, encode_cursor
from isfitness.application.dtos import FeedPage
from isfitness.application.mappers import build_post_dto
from isfitness.domain.ports.cache import FeedCache
from isfitness.domain.ports.repositories import (
    CommentRepository,
    LikeRepository,
    PostRepository,
    ProductRepository,
    UserRepository,
)

FEED_CACHE_TTL_SECONDS = 30


class GetFeed:
    def __init__(
        self,
        posts: PostRepository,
        users: UserRepository,
        comments: CommentRepository,
        likes: LikeRepository,
        products: ProductRepository,
        feed_cache: FeedCache,
        *,
        use_denormalized_counts: bool = False,
    ) -> None:
        self._posts = posts
        self._users = users
        self._comments = comments
        self._likes = likes
        self._products = products
        self._cache = feed_cache
        self._use_denormalized_counts = use_denormalized_counts

    async def execute(
        self,
        viewer_id: str,
        cursor: str | None,
        limit: int,
        post_type: str | None = None,
    ) -> FeedPage:
        version = await self._cache.version()
        cached = await self._cache.get_page(
            version, viewer_id, cursor, limit, post_type=post_type
        )
        if cached is not None:
            return FeedPage.model_validate_json(cached)

        key = decode_cursor(cursor) if cursor else None
        rows = await self._posts.list_feed(key, limit + 1, post_type=post_type)
        has_more = len(rows) > limit
        page_rows = rows[:limit]

        if page_rows:
            post_ids = [p.id for p in page_rows]
            user_ids = list({p.user_id for p in page_rows})
            if self._use_denormalized_counts:
                comments_counts = {p.id: p.comments_count for p in page_rows}
                likes_counts = {p.id: p.likes_count for p in page_rows}
            else:
                comments_counts = await self._comments.count_by_posts(post_ids)
                likes_counts = await self._likes.count_by_posts(post_ids)
            liked_ids = await self._likes.liked_post_ids(viewer_id, post_ids)
            product_ids = list(
                {
                    pid
                    for p in page_rows
                    for pid in (p.product_id, p.alternative_product_id)
                    if pid
                }
            )
            authors = await self._users.get_by_ids(user_ids)
            products = (
                await self._products.get_by_ids(product_ids) if product_ids else {}
            )
        else:
            authors = {}
            comments_counts, likes_counts, liked_ids, products = {}, {}, set(), {}

        next_cursor = (
            encode_cursor(page_rows[-1].created_at, page_rows[-1].id)
            if has_more and page_rows
            else None
        )
        page = FeedPage(
            posts=[
                build_post_dto(
                    post=post,
                    author=authors.get(post.user_id),
                    product=products.get(post.product_id) if post.product_id else None,
                    comments_count=comments_counts.get(post.id, 0),
                    likes_count=likes_counts.get(post.id, 0),
                    liked_by_me=post.id in liked_ids,
                    alternative_product=(
                        products.get(post.alternative_product_id)
                        if post.alternative_product_id
                        else None
                    ),
                )
                for post in page_rows
            ],
            next_cursor=next_cursor,
        )
        await self._cache.set_page(
            version,
            viewer_id,
            cursor,
            limit,
            page.model_dump_json().encode("utf-8"),
            FEED_CACHE_TTL_SECONDS,
            post_type=post_type,
        )
        return page
