"""Feed: paginación keyset con cursor — páginas completas y final con null."""
from __future__ import annotations

from isfitness.application.dtos import PostDTO
from isfitness.domain.entities.post import Post
from isfitness.domain.ids import new_id
from tests.conftest import make_user


async def _seed_feed(users, posts, clock, count: int) -> list[Post]:
    author = await users.add(make_user())
    seeded = [
        await posts.add(
            Post(
                id=new_id(),
                user_id=author.id,
                content=f"post {i}",
                image_id=None,
                product_id=None,
                created_at=clock.now(),
            )
        )
        for i in range(count)
    ]
    return seeded


async def test_feed_cursor_pagination(get_feed, users, posts, clock):
    seeded = await _seed_feed(users, posts, clock, 25)

    # seeded se crea en orden temporal ascendente → el feed (DESC)
    # empieza por los MÁS RECIENTES: seeded[24] ... seeded[0].
    page1 = await get_feed.execute(viewer_id="x", cursor=None, limit=10)
    assert [p.id for p in page1.posts] == [p.id for p in seeded[15:]][::-1]
    assert page1.next_cursor is not None

    # Página 2 con el cursor.
    page2 = await get_feed.execute(viewer_id="x", cursor=page1.next_cursor, limit=10)
    assert [p.id for p in page2.posts] == [p.id for p in seeded[5:15]][::-1]
    assert page2.next_cursor is not None

    # Página 3: los 5 restantes y next_cursor null (no hay más).
    page3 = await get_feed.execute(viewer_id="x", cursor=page2.next_cursor, limit=10)
    assert [p.id for p in page3.posts] == [p.id for p in seeded[:5]][::-1]
    assert page3.next_cursor is None

    # Sin solapamiento entre páginas.
    ids = {p.id for p in page1.posts} | {p.id for p in page2.posts} | {
        p.id for p in page3.posts
    }
    assert len(ids) == 25


async def test_feed_cache_key_is_per_viewer(get_feed, users, posts, likes, clock, feed_cache):
    """P0: la cache key incluye viewer_id — dos usuarios con el mismo cursor
    no comparten página cacheada (liked_by_me es por solicitante)."""
    from tests.conftest import make_post

    author = await users.add(make_user())
    viewer_a = await users.add(make_user(email="b@ejemplo.com", username="b_fit"))
    viewer_b = await users.add(make_user(email="c@ejemplo.com", username="c_fit"))
    post = await posts.add(make_post(author.id))

    from isfitness.application.use_cases.like_post import LikePost

    await LikePost(posts, likes, feed_cache, clock).execute(
        user_id=viewer_b.id, post_id=post.id
    )

    page_a = await get_feed.execute(viewer_id=viewer_a.id, cursor=None, limit=10)
    page_b = await get_feed.execute(viewer_id=viewer_b.id, cursor=None, limit=10)

    # liked_by_me correcto para cada solicitante con el MISMO cursor.
    assert page_a.posts[0].liked_by_me is False
    assert page_b.posts[0].liked_by_me is True

    # Una página cacheada por viewer: claves distintas en el cache.
    keys = list(feed_cache.pages)
    assert len(keys) == 2
    assert any(f"viewer={viewer_a.id}" in k for k in keys)
    assert any(f"viewer={viewer_b.id}" in k for k in keys)
    key_a = next(k for k in keys if f"viewer={viewer_a.id}" in k)
    key_b = next(k for k in keys if f"viewer={viewer_b.id}" in k)
    assert key_a != key_b


async def test_feed_empty_returns_null_cursor(get_feed):
    page = await get_feed.execute(viewer_id="x", cursor=None, limit=20)
    assert page.posts == []
    assert page.next_cursor is None


async def test_feed_cache_hit_after_first_read(get_feed, users, posts, clock, feed_cache):
    await _seed_feed(users, posts, clock, 3)
    page1 = await get_feed.execute(viewer_id="x", cursor=None, limit=2)
    assert len(page1.posts) == 2
    # La página quedó cacheada bajo la versión actual.
    assert feed_cache.pages  # cache-aside pobló el cache
    page2 = await get_feed.execute(viewer_id="x", cursor=None, limit=2)
    assert [p.id for p in page2.posts] == [p.id for p in page1.posts]


async def test_post_dto_shape(get_feed, users, posts, clock):
    await _seed_feed(users, posts, clock, 1)
    page = await get_feed.execute(viewer_id="x", cursor=None, limit=20)
    dto: PostDTO = page.posts[0]
    assert dto.user.username == "ana_fit"
    assert dto.likes_count == 0
    assert dto.comments_count == 0
    assert dto.liked_by_me is False
    assert dto.product is None
