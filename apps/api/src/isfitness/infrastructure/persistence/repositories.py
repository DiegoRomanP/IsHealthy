from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from isfitness.application.errors import AlreadyExistsError
from isfitness.domain.entities.claim_alert import ClaimAlert
from isfitness.domain.entities.comment import Comment
from isfitness.domain.entities.health_score import Warning
from isfitness.domain.entities.ingredient import Ingredient
from isfitness.domain.entities.like import Like
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.entities.post import Post
from isfitness.domain.entities.product import Product
from isfitness.domain.entities.user import User, UserRef
from isfitness.domain.ports.repositories import CursorKey
from isfitness.domain.scoring.matching import IngredientMatch
from isfitness.infrastructure.persistence.models import (
    CommentORM,
    IngredientORM,
    LikeORM,
    PostORM,
    ProductORM,
    UserORM,
)


def _user_from_orm(obj: UserORM) -> User:
    return User(
        id=obj.id,
        email=obj.email,
        username=obj.username,
        password_hash=obj.password_hash,
        created_at=obj.created_at,
    )


def _post_from_orm(obj: PostORM) -> Post:
    return Post(
        id=obj.id,
        user_id=obj.user_id,
        content=obj.content,
        image_id=obj.image_id,
        product_id=obj.product_id,
        created_at=obj.created_at,
        post_type=obj.post_type or "discovery",
        alternative_product_id=obj.alternative_product_id,
    )


def _comment_from_orm(obj: CommentORM) -> Comment:
    return Comment(
        id=obj.id,
        post_id=obj.post_id,
        user_id=obj.user_id,
        content=obj.content,
        created_at=obj.created_at,
    )


def _nutrition_from_json(data: dict | None) -> NutritionPerServing | None:
    if data is None:
        return None

    def dec(key: str) -> Decimal | None:
        value = data.get(key)
        return None if value is None else Decimal(str(value))

    return NutritionPerServing(
        serving_size=data.get("serving_size"),
        calories_kcal=dec("calories_kcal"),
        sugars_g=dec("sugars_g"),
        added_sugars_g=dec("added_sugars_g"),
        sodium_mg=dec("sodium_mg"),
        saturated_fat_g=dec("saturated_fat_g"),
        fiber_g=dec("fiber_g"),
        protein_g=dec("protein_g"),
    )


def _nutrition_to_json(nutrition: NutritionPerServing | None) -> dict | None:
    if nutrition is None:
        return None
    return {
        "serving_size": nutrition.serving_size,
        "calories_kcal": str(nutrition.calories_kcal) if nutrition.calories_kcal is not None else None,
        "sugars_g": str(nutrition.sugars_g) if nutrition.sugars_g is not None else None,
        "added_sugars_g": str(nutrition.added_sugars_g) if nutrition.added_sugars_g is not None else None,
        "sodium_mg": str(nutrition.sodium_mg) if nutrition.sodium_mg is not None else None,
        "saturated_fat_g": str(nutrition.saturated_fat_g) if nutrition.saturated_fat_g is not None else None,
        "fiber_g": str(nutrition.fiber_g) if nutrition.fiber_g is not None else None,
        "protein_g": str(nutrition.protein_g) if nutrition.protein_g is not None else None,
    }


def _matches_from_json(data: list[dict] | None) -> tuple[IngredientMatch, ...]:
    return tuple(
        IngredientMatch(
            text=item["text"],
            matched=bool(item["matched"]),
            name=item.get("name"),
            harm_score=item.get("harm_score"),
            category=item.get("category"),
            description=item.get("description"),
        )
        for item in (data or [])
    )


def _matches_to_json(matches: tuple[IngredientMatch, ...]) -> list[dict]:
    return [
        {
            "text": m.text,
            "matched": m.matched,
            "name": m.name,
            "harm_score": m.harm_score,
            "category": m.category,
            "description": m.description,
        }
        for m in matches
    ]


def _claim_alerts_from_json(data: list[dict] | None) -> tuple[ClaimAlert, ...]:
    return tuple(
        ClaimAlert(
            code=item["code"],
            severity=item["severity"],
            claim_detected=item["claim_detected"],
            evidence=tuple(item.get("evidence") or ()),
            explanation=item["explanation"],
        )
        for item in (data or [])
    )


def _claim_alerts_to_json(alerts: tuple[ClaimAlert, ...]) -> list[dict]:
    return [
        {
            "code": a.code,
            "severity": a.severity,
            "claim_detected": a.claim_detected,
            "evidence": list(a.evidence),
            "explanation": a.explanation,
        }
        for a in alerts
    ]


def _product_from_orm(obj: ProductORM) -> Product:
    return Product(
        id=obj.id,
        name=obj.name,
        brand=obj.brand,
        fingerprint=obj.fingerprint,
        created_at=obj.created_at,
        score=obj.score,
        classification=obj.classification,
        nutrition=_nutrition_from_json(obj.nutrition),
        ingredients=_matches_from_json(obj.ingredients),
        warnings=tuple(
            Warning(type=w["type"], code=w["code"], message=w["message"])
            for w in (obj.warnings or [])
        ),
        analysis_count=obj.analysis_count or 0,
        barcode=obj.barcode,
        category=obj.category,
        nova_group=obj.nova_group,
        front_claims=tuple(obj.front_claims or ()),
        claim_alerts=_claim_alerts_from_json(obj.claim_alerts),
        verification_status=obj.verification_status or "unverified",
        ocr_confidence=float(obj.ocr_confidence) if obj.ocr_confidence is not None else None,
        recognition_source=obj.recognition_source or "ocr_fast",
        image_id=obj.image_id,
    )


class SqlAlchemyUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: str) -> User | None:
        obj = await self._session.get(UserORM, user_id)
        return _user_from_orm(obj) if obj is not None else None

    async def get_ref_by_id(self, user_id: str) -> UserRef | None:
        row = (
            await self._session.execute(
                select(UserORM.id, UserORM.username).where(UserORM.id == user_id)
            )
        ).first()
        return UserRef(id=row.id, username=row.username) if row is not None else None

    async def get_by_ids(self, user_ids: list[str]) -> dict[str, User]:
        if not user_ids:
            return {}
        objs = (await self._session.scalars(select(UserORM).where(UserORM.id.in_(user_ids)))).all()
        return {obj.id: _user_from_orm(obj) for obj in objs}

    async def get_by_email(self, email: str) -> User | None:
        obj = await self._session.scalar(
            select(UserORM).where(UserORM.email == email)
        )
        return _user_from_orm(obj) if obj is not None else None

    async def get_by_username(self, username: str) -> User | None:
        obj = await self._session.scalar(
            select(UserORM).where(UserORM.username == username)
        )
        return _user_from_orm(obj) if obj is not None else None

    async def add(self, user: User) -> User:
        self._session.add(
            UserORM(
                id=user.id,
                email=user.email,
                username=user.username,
                password_hash=user.password_hash,
                created_at=user.created_at,
            )
        )
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise AlreadyExistsError("El email o username ya está registrado") from exc
        return user


class SqlAlchemyPostRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, post_id: str) -> Post | None:
        obj = await self._session.get(PostORM, post_id)
        return _post_from_orm(obj) if obj is not None else None

    async def add(self, post: Post) -> Post:
        self._session.add(
            PostORM(
                id=post.id,
                user_id=post.user_id,
                content=post.content,
                image_id=post.image_id,
                product_id=post.product_id,
                created_at=post.created_at,
                post_type=post.post_type,
                alternative_product_id=post.alternative_product_id,
            )
        )
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise AlreadyExistsError("El post viola una restricción de integridad") from exc
        return post

    async def delete(self, post: Post) -> None:
        obj = await self._session.get(PostORM, post.id)
        if obj is not None:
            await self._session.delete(obj)
            await self._session.flush()

    async def list_feed(
        self, cursor: CursorKey | None, limit: int, post_type: str | None = None
    ) -> list[Post]:
        stmt = (
            select(PostORM)
            .order_by(PostORM.created_at.desc(), PostORM.id.desc())
            .limit(limit)
        )
        if post_type is not None:
            stmt = stmt.where(PostORM.post_type == post_type)
        if cursor is not None:
            created_at, entity_id = cursor
            stmt = stmt.where(tuple_(PostORM.created_at, PostORM.id) < (created_at, entity_id))
        objs = (await self._session.scalars(stmt)).all()
        return [_post_from_orm(obj) for obj in objs]


class SqlAlchemyCommentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, comment: Comment) -> Comment:
        self._session.add(
            CommentORM(
                id=comment.id,
                post_id=comment.post_id,
                user_id=comment.user_id,
                content=comment.content,
                created_at=comment.created_at,
            )
        )
        await self._session.flush()
        return comment

    async def list_by_post(
        self, post_id: str, cursor: CursorKey | None, limit: int
    ) -> list[Comment]:
        stmt = (
            select(CommentORM)
            .where(CommentORM.post_id == post_id)
            .order_by(CommentORM.created_at.desc(), CommentORM.id.desc())
            .limit(limit)
        )
        if cursor is not None:
            created_at, entity_id = cursor
            stmt = stmt.where(
                tuple_(CommentORM.created_at, CommentORM.id) < (created_at, entity_id)
            )
        objs = (await self._session.scalars(stmt)).all()
        return [_comment_from_orm(obj) for obj in objs]

    async def count_by_posts(self, post_ids: list[str]) -> dict[str, int]:
        if not post_ids:
            return {}
        stmt = (
            select(CommentORM.post_id, func.count())
            .where(CommentORM.post_id.in_(post_ids))
            .group_by(CommentORM.post_id)
        )
        rows = (await self._session.execute(stmt)).all()
        return {post_id: count for post_id, count in rows}


class SqlAlchemyLikeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, like: Like) -> None:
        stmt = (
            pg_insert(LikeORM)
            .values(user_id=like.user_id, post_id=like.post_id, created_at=like.created_at)
            .on_conflict_do_nothing(index_elements=["user_id", "post_id"])
        )
        await self._session.execute(stmt)

    async def remove(self, user_id: str, post_id: str) -> None:
        stmt = LikeORM.__table__.delete().where(
            LikeORM.user_id == user_id, LikeORM.post_id == post_id
        )
        await self._session.execute(stmt)

    async def count_by_post(self, post_id: str) -> int:
        stmt = select(func.count()).select_from(LikeORM).where(LikeORM.post_id == post_id)
        return int(await self._session.scalar(stmt) or 0)

    async def count_by_posts(self, post_ids: list[str]) -> dict[str, int]:
        if not post_ids:
            return {}
        stmt = (
            select(LikeORM.post_id, func.count())
            .where(LikeORM.post_id.in_(post_ids))
            .group_by(LikeORM.post_id)
        )
        rows = (await self._session.execute(stmt)).all()
        return {post_id: count for post_id, count in rows}

    async def liked_post_ids(self, user_id: str, post_ids: list[str]) -> set[str]:
        if not post_ids:
            return set()
        stmt = select(LikeORM.post_id).where(
            LikeORM.user_id == user_id, LikeORM.post_id.in_(post_ids)
        )
        return set(await self._session.scalars(stmt))


class SqlAlchemyProductRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, product_id: str) -> Product | None:
        obj = await self._session.get(ProductORM, product_id)
        return _product_from_orm(obj) if obj is not None else None

    async def get_by_ids(self, product_ids: list[str]) -> dict[str, Product]:
        if not product_ids:
            return {}
        objs = (
            await self._session.scalars(
                select(ProductORM).where(ProductORM.id.in_(product_ids))
            )
        ).all()
        return {obj.id: _product_from_orm(obj) for obj in objs}

    async def get_by_fingerprint(self, fingerprint: str) -> Product | None:
        obj = await self._session.scalar(
            select(ProductORM).where(ProductORM.fingerprint == fingerprint)
        )
        return _product_from_orm(obj) if obj is not None else None

    async def get_by_barcode(self, barcode: str) -> Product | None:
        obj = await self._session.scalar(
            select(ProductORM).where(ProductORM.barcode == barcode)
        )
        return _product_from_orm(obj) if obj is not None else None

    async def add(self, product: Product) -> Product:
        try:
            async with self._session.begin_nested():
                self._session.add(
                    ProductORM(
                        id=product.id,
                        name=product.name,
                        brand=product.brand,
                        fingerprint=product.fingerprint,
                        created_at=product.created_at,
                        score=product.score,
                        classification=product.classification,
                        nutrition=_nutrition_to_json(product.nutrition),
                        ingredients=_matches_to_json(product.ingredients),
                        warnings=[
                            {"type": w.type, "code": w.code, "message": w.message}
                            for w in product.warnings
                        ],
                        analysis_count=product.analysis_count,
                        barcode=product.barcode,
                        category=product.category,
                        nova_group=product.nova_group,
                        front_claims=list(product.front_claims),
                        claim_alerts=_claim_alerts_to_json(product.claim_alerts),
                        verification_status=product.verification_status,
                        ocr_confidence=(
                            Decimal(str(round(product.ocr_confidence, 3)))
                            if product.ocr_confidence is not None
                            else None
                        ),
                        recognition_source=product.recognition_source,
                        image_id=product.image_id,
                    )
                )
                await self._session.flush()
        except IntegrityError as exc:
            raise AlreadyExistsError("El producto ya fue analizado") from exc
        return product

    async def search(
        self, query: str | None, cursor: CursorKey | None, limit: int
    ) -> list[Product]:
        stmt = (
            select(ProductORM)
            .order_by(ProductORM.created_at.desc(), ProductORM.id.desc())
            .limit(limit)
        )
        if query:
            escaped = (
                query.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            pattern = f"%{escaped}%"
            stmt = stmt.where(
                or_(
                    ProductORM.name.ilike(pattern, escape="\\"),
                    ProductORM.brand.ilike(pattern, escape="\\"),
                )
            )
        if cursor is not None:
            created_at, entity_id = cursor
            stmt = stmt.where(
                tuple_(ProductORM.created_at, ProductORM.id) < (created_at, entity_id)
            )
        objs = (await self._session.scalars(stmt)).all()
        return [_product_from_orm(obj) for obj in objs]

    async def list_alternatives(
        self, category: str, min_score: int, exclude_product_id: str, limit: int
    ) -> list[Product]:
        stmt = (
            select(ProductORM)
            .where(
                ProductORM.category == category,
                ProductORM.score.is_not(None),
                ProductORM.score >= min_score,
                ProductORM.id != exclude_product_id,
            )
            .order_by(
                ProductORM.score.desc(),
                ProductORM.analysis_count.desc(),
                ProductORM.id.asc(),
            )
            .limit(limit)
        )
        objs = (await self._session.scalars(stmt)).all()
        return [_product_from_orm(obj) for obj in objs]

    async def update_verification_status(self, product_id: str, status: str) -> None:
        stmt = (
            update(ProductORM)
            .where(ProductORM.id == product_id)
            .values(verification_status=status)
        )
        await self._session.execute(stmt)

    async def bump_analysis_count(self, product_id: str) -> None:
        stmt = (
            update(ProductORM)
            .where(ProductORM.id == product_id)
            .values(analysis_count=ProductORM.analysis_count + 1)
        )
        await self._session.execute(stmt)


class SqlAlchemyIngredientRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> list[Ingredient]:
        stmt = select(IngredientORM).order_by(IngredientORM.name)
        objs = (await self._session.scalars(stmt)).all()
        return [_ingredient_from_orm(obj) for obj in objs]


def _ingredient_from_orm(obj: IngredientORM) -> Ingredient:
    return Ingredient(
        id=obj.id,
        name=obj.name,
        aliases=tuple(obj.aliases or ()),
        category=obj.category,
        harm_score=obj.harm_score,
        description=obj.description,
        source=obj.source,
    )
