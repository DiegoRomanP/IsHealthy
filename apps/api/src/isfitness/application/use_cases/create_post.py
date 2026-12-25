"""CreatePost: publica al feed con counts en cero (201).

Valida que product_id exista (404) y que image_id exista en el
almacenamiento (404 IMAGE_NOT_FOUND, .docs/backend/api.md §6), e invalida el cache
del feed (bump de versión). Al menos uno de content/image_id/product_id
debe existir — reforzado por el esquema de presentation.
"""
from __future__ import annotations

from isfitness.application.dtos import PostDTO
from isfitness.application.errors import (
    BusinessValidationError,
    ImageNotFoundError,
    NotFoundError,
)
from isfitness.application.mappers import build_post_dto
from isfitness.domain.entities.post import Post
from isfitness.domain.entities.user import UserRef
from isfitness.domain.ids import new_id
from isfitness.domain.ports.cache import FeedCache
from isfitness.domain.ports.clock import Clock
from isfitness.domain.ports.repositories import PostRepository, ProductRepository
from isfitness.domain.ports.storage import PostImageStorage


class CreatePost:
    def __init__(
        self,
        posts: PostRepository,
        products: ProductRepository,
        images: PostImageStorage,
        feed_cache: FeedCache,
        clock: Clock,
    ) -> None:
        self._posts = posts
        self._products = products
        self._images = images
        self._feed_cache = feed_cache
        self._clock = clock

    async def execute(
        self,
        actor: UserRef,
        *,
        content: str | None,
        image_id: str | None,
        product_id: str | None,
    ) -> PostDTO:
        if not content and not image_id and not product_id:
            raise BusinessValidationError(
                "El post debe incluir content, image_id o product_id"
            )
        product = None
        if product_id is not None:
            product = await self._products.get(product_id)
            if product is None:
                raise NotFoundError("Producto no encontrado")
        if image_id is not None and not await self._images.exists_post_image(
            image_id
        ):
            raise ImageNotFoundError("Imagen no encontrada")
        post = await self._posts.add(
            Post(
                id=new_id(),
                user_id=actor.id,
                content=content,
                image_id=image_id,
                product_id=product_id,
                created_at=self._clock.now(),
            )
        )
        await self._feed_cache.invalidate()
        return build_post_dto(
            post=post,
            author=actor,
            product=product,
            comments_count=0,
            likes_count=0,
            liked_by_me=False,
        )
