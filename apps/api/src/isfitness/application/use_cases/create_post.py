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
from isfitness.domain.ports.storage import IdempotencyStore, PostImageStorage

ALLOWED_POST_TYPES = (
    "warning",
    "misleading_claim",
    "review",
    "alternative",
    "discovery",
)


class CreatePost:
    def __init__(
        self,
        posts: PostRepository,
        products: ProductRepository,
        images: PostImageStorage,
        feed_cache: FeedCache,
        clock: Clock,
        *,
        idempotency: IdempotencyStore | None = None,
    ) -> None:
        self._posts = posts
        self._products = products
        self._images = images
        self._feed_cache = feed_cache
        self._clock = clock
        self._idempotency = idempotency

    async def execute(
        self,
        actor: UserRef,
        *,
        content: str | None,
        image_id: str | None,
        product_id: str | None,
        post_type: str = "discovery",
        alternative_product_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> PostDTO:
        if idempotency_key and self._idempotency is not None:
            cached = await self._idempotency.get(f"post:{actor.id}", idempotency_key)
            if cached is not None:
                return PostDTO.model_validate_json(cached)
        if not content and not image_id and not product_id:
            raise BusinessValidationError(
                "El post debe incluir content, image_id o product_id"
            )
        if post_type not in ALLOWED_POST_TYPES:
            raise BusinessValidationError("Tipo de publicación inválido")
        product = None
        if product_id is not None:
            product = await self._products.get(product_id)
            if product is None:
                raise NotFoundError("Producto no encontrado")
        alternative_product = None
        if alternative_product_id is not None:
            alternative_product = await self._products.get(alternative_product_id)
            if alternative_product is None:
                raise NotFoundError("Producto alternativo no encontrado")
        if image_id is not None:
            is_owned_by = getattr(self._images, "is_owned_by", None)
            if callable(is_owned_by) and not await is_owned_by(image_id, actor.id):
                raise ImageNotFoundError("Imagen no encontrada")
            if not await self._images.exists_post_image(image_id):
                raise ImageNotFoundError("Imagen no encontrada")
        post = await self._posts.add(
            Post(
                id=new_id(),
                user_id=actor.id,
                content=content,
                image_id=image_id,
                product_id=product_id,
                created_at=self._clock.now(),
                post_type=post_type,
                alternative_product_id=alternative_product_id,
            )
        )
        if image_id is not None:
            mark_attached = getattr(self._images, "mark_attached", None)
            if callable(mark_attached):
                await mark_attached(image_id)
        await self._feed_cache.invalidate()
        dto = build_post_dto(
            post=post,
            author=actor,
            product=product,
            comments_count=0,
            likes_count=0,
            liked_by_me=False,
            alternative_product=alternative_product,
        )
        if idempotency_key and self._idempotency is not None:
            await self._idempotency.save(
                f"post:{actor.id}",
                idempotency_key,
                dto.model_dump_json().encode("utf-8"),
            )
        return dto
