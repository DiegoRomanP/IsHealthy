"""Fixtures compartidas: adaptadores fake + casos de uso cableados."""
from __future__ import annotations

import pytest

from isfitness.application.use_cases.create_comment import CreateComment
from isfitness.application.use_cases.create_post import CreatePost
from isfitness.application.use_cases.delete_post import DeletePost
from isfitness.application.use_cases.get_feed import GetFeed
from isfitness.application.use_cases.get_image import GetImage
from isfitness.application.use_cases.get_post import GetPost
from isfitness.application.use_cases.like_post import LikePost
from isfitness.application.use_cases.list_comments import ListComments
from isfitness.application.use_cases.login_user import LoginUser
from isfitness.application.use_cases.register_user import RegisterUser
from isfitness.application.use_cases.unlike_post import UnlikePost
from isfitness.application.use_cases.upload_image import UploadImage
from isfitness.domain.ids import new_id
from isfitness.domain.entities.post import Post
from isfitness.domain.entities.user import User
from tests.fakes import (
    FakeClock,
    FakeCommentRepository,
    FakeHasher,
    FakeLikeRepository,
    FakePostImageStorage,
    FakePostRepository,
    FakeProductRepository,
    FakeTokenService,
    FakeUserRepository,
    NoopFeedCache,
)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def users() -> FakeUserRepository:
    return FakeUserRepository()


@pytest.fixture
def posts() -> FakePostRepository:
    return FakePostRepository()


@pytest.fixture
def comments() -> FakeCommentRepository:
    return FakeCommentRepository()


@pytest.fixture
def likes() -> FakeLikeRepository:
    return FakeLikeRepository()


@pytest.fixture
def products() -> FakeProductRepository:
    return FakeProductRepository()


@pytest.fixture
def feed_cache() -> NoopFeedCache:
    return NoopFeedCache()


@pytest.fixture
def register_user(users, clock) -> RegisterUser:
    return RegisterUser(users, FakeHasher(), FakeTokenService(), clock)


@pytest.fixture
def login_user(users) -> LoginUser:
    return LoginUser(users, FakeHasher(), FakeTokenService())


@pytest.fixture
def images() -> FakePostImageStorage:
    return FakePostImageStorage()


@pytest.fixture
def upload_image(images) -> UploadImage:
    return UploadImage(images)


@pytest.fixture
def get_image(images) -> GetImage:
    return GetImage(images)


@pytest.fixture
def create_post(posts, products, images, feed_cache, clock) -> CreatePost:
    return CreatePost(posts, products, images, feed_cache, clock)


@pytest.fixture
def delete_post(posts, feed_cache) -> DeletePost:
    return DeletePost(posts, feed_cache)


@pytest.fixture
def get_post(users, posts, comments, likes, products) -> GetPost:
    return GetPost(posts, users, comments, likes, products)


@pytest.fixture
def get_feed(users, posts, comments, likes, products, feed_cache) -> GetFeed:
    return GetFeed(posts, users, comments, likes, products, feed_cache)


@pytest.fixture
def list_comments(posts, comments, users) -> ListComments:
    return ListComments(posts, comments, users)


@pytest.fixture
def create_comment(posts, comments, feed_cache, clock) -> CreateComment:
    return CreateComment(posts, comments, feed_cache, clock)


@pytest.fixture
def like_post(posts, likes, feed_cache, clock) -> LikePost:
    return LikePost(posts, likes, feed_cache, clock)


@pytest.fixture
def unlike_post(posts, likes, feed_cache) -> UnlikePost:
    return UnlikePost(posts, likes, feed_cache)


def make_user(email: str = "ana@ejemplo.com", username: str = "ana_fit") -> User:
    from datetime import datetime, timezone

    return User(
        id=new_id(),
        email=email,
        username=username,
        password_hash="hashed:S3creta!2026",
        created_at=datetime(2026, 12, 17, 2, 0, 0, tzinfo=timezone.utc),
    )


def make_post(user_id: str, content: str = "hola") -> Post:
    from datetime import datetime, timezone

    return Post(
        id=new_id(),
        user_id=user_id,
        content=content,
        image_id=None,
        product_id=None,
        created_at=datetime(2026, 12, 17, 2, 5, 0, tzinfo=timezone.utc),
    )
