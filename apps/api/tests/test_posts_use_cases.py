"""Posts/likes/comments: autor puede borrar, ajano no; like idempotente."""
from __future__ import annotations

import pytest

from isfitness.application.errors import ForbiddenError, NotFoundError
from tests.conftest import make_post, make_user


async def test_create_post_bumps_feed_cache(create_post, users, feed_cache):
    author = await users.add(make_user())
    dto = await create_post.execute(author, content="Mi colación", image_id=None, product_id=None)
    assert dto.user.username == author.username
    assert dto.comments_count == 0 and dto.likes_count == 0
    assert dto.liked_by_me is False
    assert feed_cache.invalidations == 1  # invalidación simple en writes


async def test_create_post_requires_any_field(create_post):
    author = make_user()
    from isfitness.application.errors import BusinessValidationError

    with pytest.raises(BusinessValidationError):
        await create_post.execute(author, content=None, image_id=None, product_id=None)


async def test_create_post_unknown_product_404(create_post):
    author = make_user()
    with pytest.raises(NotFoundError):
        await create_post.execute(
            author, content=None, image_id=None, product_id="no_existe_123"
        )


async def test_create_post_checks_image_existence_without_downloading(
    posts, products, feed_cache, clock
):
    from isfitness.application.errors import ImageNotFoundError
    from isfitness.application.use_cases.create_post import CreatePost
    from tests.fakes import FakePostImageStorage

    class SpyPostImageStorage(FakePostImageStorage):
        def __init__(self) -> None:
            super().__init__()
            self.exists_calls: list[str] = []
            self.get_calls: list[str] = []

        async def exists_post_image(self, image_id: str) -> bool:
            self.exists_calls.append(image_id)
            return image_id in self._images

        async def get_post_image(self, image_id: str):
            self.get_calls.append(image_id)
            return await super().get_post_image(image_id)

    storage = SpyPostImageStorage()
    use_case = CreatePost(posts, products, storage, feed_cache, clock)
    author = make_user()
    image_id = await storage.save_post_image(b"img", "image/png")

    dto = await use_case.execute(
        author, content=None, image_id=image_id, product_id=None
    )
    assert dto.image_id == image_id
    assert storage.exists_calls == [image_id]
    assert storage.get_calls == []

    with pytest.raises(ImageNotFoundError):
        await use_case.execute(
            author, content=None, image_id="missing_img", product_id=None
        )
    assert storage.exists_calls == [image_id, "missing_img"]
    assert storage.get_calls == []


async def test_delete_post_of_another_user_forbidden(
    delete_post, users, posts, feed_cache
):
    ana = await users.add(make_user())
    luis = await users.add(make_user(email="luis@ejemplo.com", username="luis_run"))
    post = await posts.add(make_post(user_id=ana.id))
    with pytest.raises(ForbiddenError):
        await delete_post.execute(user_id=luis.id, post_id=post.id)
    assert await posts.get(post.id) is not None  # sigue vivo


async def test_delete_own_post_ok(delete_post, users, posts):
    ana = await users.add(make_user())
    post = await posts.add(make_post(user_id=ana.id))
    await delete_post.execute(user_id=ana.id, post_id=post.id)
    assert await posts.get(post.id) is None


async def test_delete_missing_post_404(delete_post):
    with pytest.raises(NotFoundError):
        await delete_post.execute(user_id="x", post_id="no_existe")


async def test_get_post_with_counts(get_post, users, posts, comments, likes):
    ana = await users.add(make_user())
    post = await posts.add(make_post(user_id=ana.id))
    from isfitness.domain.entities.comment import Comment
    from isfitness.domain.ids import new_id

    await comments.add(
        Comment(
            id=new_id(), post_id=post.id, user_id=ana.id,
            content="hola", created_at=post.created_at,
        )
    )
    dto = await get_post.execute(viewer_id=ana.id, post_id=post.id)
    assert dto.comments_count == 1
    assert dto.likes_count == 0
    assert dto.liked_by_me is False


async def test_get_missing_post_404(get_post):
    with pytest.raises(NotFoundError):
        await get_post.execute(viewer_id="x", post_id="no_existe")


async def test_like_is_idempotent(like_post, unlike_post, users, posts, feed_cache):
    ana = await users.add(make_user())
    post = await posts.add(make_post(user_id=ana.id))

    first = await like_post.execute(user_id=ana.id, post_id=post.id)
    assert first.likes_count == 1 and first.liked_by_me is True
    assert feed_cache.invalidations == 1

    # Like repetido → igual resultado (201 en HTTP), sin duplicar el like.
    second = await like_post.execute(user_id=ana.id, post_id=post.id)
    assert second.likes_count == 1
    assert feed_cache.invalidations == 2

    # Unlike idempotente: existía → 204; no existía → igual 204.
    await unlike_post.execute(user_id=ana.id, post_id=post.id)
    assert feed_cache.invalidations == 3
    again = await unlike_post.execute(user_id=ana.id, post_id=post.id)
    assert again.likes_count == 0
    assert feed_cache.invalidations == 4


async def test_like_missing_post_404(like_post):
    with pytest.raises(NotFoundError):
        await like_post.execute(user_id="x", post_id="no_existe")


async def test_comment_flow(
    create_comment, list_comments, users, posts, feed_cache, clock
):
    ana = await users.add(make_user())
    post = await posts.add(make_post(user_id=ana.id))

    dto = await create_comment.execute(
        actor=ana, post_id=post.id, content="¿Qué score le dio?"
    )
    assert dto.user.username == "ana_fit"
    assert dto.post_id == post.id
    assert feed_cache.invalidations == 1

    page = await list_comments.execute(post_id=post.id, cursor=None, limit=20)
    assert len(page.comments) == 1
    assert page.next_cursor is None


async def test_comment_on_missing_post_404(create_comment):
    with pytest.raises(NotFoundError):
        await create_comment.execute(
            actor=make_user(), post_id="no_existe", content="hola"
        )
