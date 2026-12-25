"""Adaptadores FAKE in-memory para tests de casos de uso (sin red)."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

from isfitness.application.dtos import FeedPage
from isfitness.application.errors import AlreadyExistsError
from isfitness.domain.ids import new_id
from isfitness.domain.entities.comment import Comment
from isfitness.domain.entities.ingredient import Ingredient
from isfitness.domain.entities.like import Like
from isfitness.domain.entities.post import Post
from isfitness.domain.entities.product import Product
from isfitness.domain.entities.user import User, UserRef
from isfitness.domain.ports.cache import FeedCache
from isfitness.domain.ports.storage import StoredImage


class FakeClock:
    """UTC determinista; avanza 1 s por llamada para ordenar entidades."""

    def __init__(self, start: datetime | None = None) -> None:
        self._current = start or datetime(2026, 12, 17, 2, 0, 0, tzinfo=timezone.utc)
        self._step = timedelta(seconds=1)

    def now(self) -> datetime:
        self._current += self._step
        return self._current


class FakeHasher:
    async def hash(self, password: str) -> str:
        return f"hashed:{password}"

    async def verify(self, password: str, hashed: str) -> bool:
        return hashed == f"hashed:{password}"


class FakeTokenService:
    def create_access_token(self, user_id: str) -> str:
        return f"token:{user_id}"

    def decode_user_id(self, token: str) -> str | None:
        return token.removeprefix("token:") if token.startswith("token:") else None


class FakeUserRepository:
    def __init__(self) -> None:
        self._by_id: dict[str, User] = {}

    async def get_by_id(self, user_id: str) -> User | None:
        return self._by_id.get(user_id)

    async def get_ref_by_id(self, user_id: str) -> UserRef | None:
        user = self._by_id.get(user_id)
        return UserRef(id=user.id, username=user.username) if user else None

    async def get_by_ids(self, user_ids: list[str]) -> dict[str, User]:
        return {uid: u for uid, u in self._by_id.items() if uid in user_ids}

    async def get_by_email(self, email: str) -> User | None:
        matches = [u for u in self._by_id.values() if u.email == email]
        return matches[0] if matches else None

    async def get_by_username(self, username: str) -> User | None:
        matches = [u for u in self._by_id.values() if u.username == username]
        return matches[0] if matches else None

    async def add(self, user: User) -> User:
        if any(u.email == user.email for u in self._by_id.values()):
            raise AssertionError("unique email violado")
        if any(u.username == user.username for u in self._by_id.values()):
            raise AssertionError("unique username violado")
        self._by_id[user.id] = user
        return user


class FakePostRepository:
    def __init__(self) -> None:
        self._by_id: dict[str, Post] = {}

    async def get(self, post_id: str) -> Post | None:
        return self._by_id.get(post_id)

    async def add(self, post: Post) -> Post:
        self._by_id[post.id] = post
        return post

    async def delete(self, post: Post) -> None:
        self._by_id.pop(post.id, None)

    async def list_feed(self, cursor, limit: int) -> list[Post]:
        posts = sorted(
            self._by_id.values(),
            key=lambda p: (p.created_at, p.id),
            reverse=True,  # (created_at DESC, id DESC)
        )
        if cursor is not None:
            created_at, entity_id = cursor
            posts = [p for p in posts if (p.created_at, p.id) < (created_at, entity_id)]
        return posts[:limit]


class FakeCommentRepository:
    def __init__(self) -> None:
        self._comments: list[Comment] = []

    async def add(self, comment: Comment) -> Comment:
        self._comments.append(comment)
        return comment

    async def list_by_post(self, post_id: str, cursor, limit: int) -> list[Comment]:
        rows = sorted(
            [c for c in self._comments if c.post_id == post_id],
            key=lambda c: (c.created_at, c.id),
            reverse=True,
        )
        if cursor is not None:
            created_at, entity_id = cursor
            rows = [c for c in rows if (c.created_at, c.id) < (created_at, entity_id)]
        return rows[:limit]

    async def count_by_posts(self, post_ids: list[str]) -> dict[str, int]:
        counts = {pid: 0 for pid in post_ids}
        for comment in self._comments:
            if comment.post_id in counts:
                counts[comment.post_id] += 1
        return counts


class FakeLikeRepository:
    def __init__(self) -> None:
        self._likes: list[Like] = []

    async def add(self, like: Like) -> None:
        if any(
            l.user_id == like.user_id and l.post_id == like.post_id for l in self._likes
        ):
            return  # idempotente (unique user+post)
        self._likes.append(like)

    async def remove(self, user_id: str, post_id: str) -> None:
        self._likes = [
            l for l in self._likes if not (l.user_id == user_id and l.post_id == post_id)
        ]

    async def count_by_post(self, post_id: str) -> int:
        return sum(1 for l in self._likes if l.post_id == post_id)

    async def count_by_posts(self, post_ids: list[str]) -> dict[str, int]:
        return {
            pid: sum(1 for l in self._likes if l.post_id == pid) for pid in post_ids
        }

    async def liked_post_ids(self, user_id: str, post_ids: list[str]) -> set[str]:
        return {
            l.post_id
            for l in self._likes
            if l.user_id == user_id and l.post_id in post_ids
        }


class FakeProductRepository:
    def __init__(self, products: list[Product] | None = None) -> None:
        self._by_id = {p.id: p for p in (products or [])}
        self.get_by_fingerprint_calls = 0
        self.add_calls = 0
        self.bump_calls = 0

    async def get(self, product_id: str) -> Product | None:
        return self._by_id.get(product_id)

    async def get_by_ids(self, product_ids: list[str]) -> dict[str, Product]:
        return {pid: p for pid, p in self._by_id.items() if pid in product_ids}

    async def get_by_fingerprint(self, fingerprint: str) -> Product | None:
        self.get_by_fingerprint_calls += 1
        for product in self._by_id.values():
            if product.fingerprint == fingerprint:
                return product
        return None

    async def add(self, product: Product) -> Product:
        self.add_calls += 1
        if product.fingerprint and any(
            p.fingerprint == product.fingerprint for p in self._by_id.values()
        ):
            raise AlreadyExistsError("El producto ya fue analizado")
        self._by_id[product.id] = product
        return product

    async def search(self, query, cursor, limit: int) -> list[Product]:
        rows = sorted(
            self._by_id.values(),
            key=lambda p: (p.created_at, p.id),
            reverse=True,  # (created_at DESC, id DESC)
        )
        if query:
            needle = query.strip().lower()
            rows = [
                p
                for p in rows
                if needle in p.name.lower()
                or (p.brand is not None and needle in p.brand.lower())
            ]
        if cursor is not None:
            created_at, entity_id = cursor
            rows = [p for p in rows if (p.created_at, p.id) < (created_at, entity_id)]
        return rows[:limit]

    async def bump_analysis_count(self, product_id: str) -> None:
        self.bump_calls += 1
        product = self._by_id.get(product_id)
        if product is not None:
            self._by_id[product_id] = replace(
                product, analysis_count=product.analysis_count + 1
            )


class FakeIngredientRepository:
    def __init__(self, rows: list[Ingredient]) -> None:
        self._rows = rows

    async def list_all(self) -> list[Ingredient]:
        return list(self._rows)


class FakeAnalysisCache:
    """Cache de análisis in-memory; cuenta operaciones para aserciones."""

    def __init__(self) -> None:
        self._fingerprints: dict[str, str] = {}
        self._analyses: dict[str, bytes] = {}
        self.set_fingerprint_calls = 0
        self.set_analysis_calls = 0
        self.get_analysis_calls = 0

    async def get_fingerprint(self, image_hash: str) -> str | None:
        return self._fingerprints.get(image_hash)

    async def set_fingerprint(
        self, image_hash: str, fingerprint: str, ttl_seconds: int
    ) -> None:
        self.set_fingerprint_calls += 1
        self._fingerprints[image_hash] = fingerprint

    async def get_analysis(self, fingerprint: str) -> bytes | None:
        self.get_analysis_calls += 1
        return self._analyses.get(fingerprint)

    async def set_analysis(
        self, fingerprint: str, payload: bytes, ttl_seconds: int
    ) -> None:
        self.set_analysis_calls += 1
        self._analyses[fingerprint] = payload


class FakeImageStorage:
    """Guarda nada; devuelve claves deterministas y cuenta llamadas."""

    def __init__(self) -> None:
        self.calls = 0

    async def save_image(self, data: bytes, content_type: str) -> str | None:
        self.calls += 1
        return f"analysis/test-{self.calls}"


class FakePostImageStorage:
    """PostImageStorage in-memory: dict image_id → StoredImage."""

    def __init__(self) -> None:
        self._images: dict[str, StoredImage] = {}

    async def save_post_image(self, data: bytes, content_type: str) -> str:
        image_id = new_id()
        self._images[image_id] = StoredImage(data=data, content_type=content_type)
        return image_id

    async def get_post_image(self, image_id: str) -> StoredImage | None:
        return self._images.get(image_id)

    async def exists_post_image(self, image_id: str) -> bool:
        return image_id in self._images


class NoopFeedCache:
    """FeedCache sin red; cuenta invalidaciones para aserciones."""

    def __init__(self) -> None:
        self.invalidations = 0
        self.pages: dict[str, FeedPage] = {}

    async def version(self) -> int:
        return self.invalidations

    async def get(self, key: str) -> bytes | None:
        page = self.pages.get(key)
        return page.model_dump_json().encode("utf-8") if page else None

    async def set(self, key: str, payload: bytes, ttl_seconds: int) -> None:
        from isfitness.application.dtos import FeedPage

        self.pages[key] = FeedPage.model_validate_json(payload)

    async def invalidate(self) -> None:
        self.invalidations += 1
        self.pages.clear()
