from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from isfitness.application.errors import AlreadyExistsError, NotFoundError
from isfitness.domain.entities.analysis_job import AnalysisJob, VisualCandidate
from isfitness.domain.entities.claim_alert import ClaimAlert
from isfitness.domain.entities.comment import Comment
from isfitness.domain.entities.health_score import Warning
from isfitness.domain.entities.like import Like
from isfitness.domain.entities.nutrition import NutritionPerServing
from isfitness.domain.entities.post import Post
from isfitness.domain.entities.product import Product
from isfitness.domain.entities.user import User, UserRef
from isfitness.domain.entities.verification import (
    ProductVerification,
    VerificationSummary,
)
from isfitness.domain.ports.repositories import CursorKey
from isfitness.domain.scoring.matching import IngredientMatch
from isfitness.infrastructure.persistence.dynamodb.table import (
    ConditionalCheckFailedError,
    DynamoTableProtocol,
)

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = frozenset(
    {
        "de",
        "la",
        "el",
        "en",
        "con",
        "sin",
        "los",
        "las",
        "para",
        "del",
        "por",
        "una",
        "uno",
        "and",
        "the",
        "with",
        "for",
    }
)
_MAX_PRODUCT_TOKENS = 8
_JOB_TTL_SECONDS = 60 * 60 * 24 * 7


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _parse_iso(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _tokenize(text: str) -> list[str]:
    words = [w for w in _TOKEN_RE.findall(text.lower()) if w not in _STOPWORDS]
    unique_words = list(dict.fromkeys(words))
    if not unique_words:
        return []
    primary = unique_words[0]
    tokens = unique_words[:_MAX_PRODUCT_TOKENS]
    if len(primary) > 3:
        prefix = primary[:3]
        if prefix not in tokens:
            if len(tokens) >= _MAX_PRODUCT_TOKENS:
                tokens[-1] = prefix
            else:
                tokens.append(prefix)
    return tokens[:_MAX_PRODUCT_TOKENS]


def _user_from_item(item: dict[str, Any]) -> User:
    return User(
        id=item["id"],
        email=item["email"],
        username=item["username"],
        password_hash=item["password_hash"],
        created_at=_parse_iso(item["created_at"]),
    )


def _post_from_item(item: dict[str, Any]) -> Post:
    return Post(
        id=item["id"],
        user_id=item["user_id"],
        content=item.get("content"),
        image_id=item.get("image_id"),
        product_id=item.get("product_id"),
        created_at=_parse_iso(item["created_at"]),
        post_type=item.get("post_type", "discovery"),
        alternative_product_id=item.get("alternative_product_id"),
        likes_count=int(item.get("likes_count", 0)),
        comments_count=int(item.get("comments_count", 0)),
    )


def _comment_from_item(item: dict[str, Any]) -> Comment:
    return Comment(
        id=item["id"],
        post_id=item["post_id"],
        user_id=item["user_id"],
        content=item["content"],
        created_at=_parse_iso(item["created_at"]),
    )


def _product_to_payload(product: Product) -> str:
    nutrition = None
    if product.nutrition is not None:
        nutrition = {
            "serving_size": product.nutrition.serving_size,
            "calories_kcal": str(product.nutrition.calories_kcal) if product.nutrition.calories_kcal is not None else None,
            "sugars_g": str(product.nutrition.sugars_g) if product.nutrition.sugars_g is not None else None,
            "added_sugars_g": str(product.nutrition.added_sugars_g) if product.nutrition.added_sugars_g is not None else None,
            "sodium_mg": str(product.nutrition.sodium_mg) if product.nutrition.sodium_mg is not None else None,
            "saturated_fat_g": str(product.nutrition.saturated_fat_g) if product.nutrition.saturated_fat_g is not None else None,
            "fiber_g": str(product.nutrition.fiber_g) if product.nutrition.fiber_g is not None else None,
            "protein_g": str(product.nutrition.protein_g) if product.nutrition.protein_g is not None else None,
        }
    return json.dumps(
        {
            "id": product.id,
            "name": product.name,
            "brand": product.brand,
            "fingerprint": product.fingerprint,
            "created_at": _iso(product.created_at),
            "score": product.score,
            "classification": product.classification,
            "nutrition": nutrition,
            "ingredients": [
                {
                    "text": m.text,
                    "matched": m.matched,
                    "name": m.name,
                    "harm_score": m.harm_score,
                    "category": m.category,
                    "description": m.description,
                }
                for m in product.ingredients
            ],
            "warnings": [
                {"type": w.type, "code": w.code, "message": w.message}
                for w in product.warnings
            ],
            "analysis_count": product.analysis_count,
            "barcode": product.barcode,
            "category": product.category,
            "nova_group": product.nova_group,
            "front_claims": list(product.front_claims),
            "claim_alerts": [
                {
                    "code": a.code,
                    "severity": a.severity,
                    "claim_detected": a.claim_detected,
                    "evidence": list(a.evidence),
                    "explanation": a.explanation,
                }
                for a in product.claim_alerts
            ],
            "verification_status": product.verification_status,
            "ocr_confidence": product.ocr_confidence,
            "recognition_source": product.recognition_source,
            "image_id": product.image_id,
        }
    )


def _product_from_item(item: dict[str, Any]) -> Product:
    data = json.loads(item["payload"])
    raw_n = data.get("nutrition")
    nutrition = None
    if raw_n is not None:
        def _dec(k: str) -> Decimal | None:
            v = raw_n.get(k)
            return None if v is None else Decimal(str(v))
        nutrition = NutritionPerServing(
            serving_size=raw_n.get("serving_size"),
            calories_kcal=_dec("calories_kcal"),
            sugars_g=_dec("sugars_g"),
            added_sugars_g=_dec("added_sugars_g"),
            sodium_mg=_dec("sodium_mg"),
            saturated_fat_g=_dec("saturated_fat_g"),
            fiber_g=_dec("fiber_g"),
            protein_g=_dec("protein_g"),
        )
    return Product(
        id=data["id"],
        name=data["name"],
        brand=data.get("brand"),
        fingerprint=data.get("fingerprint"),
        created_at=_parse_iso(data["created_at"]),
        score=data.get("score"),
        classification=data.get("classification"),
        nutrition=nutrition,
        ingredients=tuple(
            IngredientMatch(
                text=m["text"],
                matched=bool(m["matched"]),
                name=m.get("name"),
                harm_score=m.get("harm_score"),
                category=m.get("category"),
                description=m.get("description"),
            )
            for m in data.get("ingredients", ())
        ),
        warnings=tuple(
            Warning(type=w["type"], code=w["code"], message=w["message"])
            for w in data.get("warnings", ())
        ),
        analysis_count=int(item.get("analysis_count", data.get("analysis_count", 0))),
        barcode=data.get("barcode"),
        category=data.get("category"),
        nova_group=data.get("nova_group"),
        front_claims=tuple(data.get("front_claims", ())),
        claim_alerts=tuple(
            ClaimAlert(
                code=a["code"],
                severity=a["severity"],
                claim_detected=a["claim_detected"],
                evidence=tuple(a.get("evidence", ())),
                explanation=a["explanation"],
            )
            for a in data.get("claim_alerts", ())
        ),
        verification_status=item.get(
            "verification_status", data.get("verification_status", "unverified")
        ),
        ocr_confidence=data.get("ocr_confidence"),
        recognition_source=data.get("recognition_source", "ocr_fast"),
        image_id=data.get("image_id"),
    )


class DynamoUserRepository:
    def __init__(self, table: DynamoTableProtocol) -> None:
        self._table = table

    async def get_by_id(self, user_id: str) -> User | None:
        item = await self._table.get_item(f"USER#{user_id}", "PROFILE")
        return _user_from_item(item) if item is not None else None

    async def get_ref_by_id(self, user_id: str) -> UserRef | None:
        user = await self.get_by_id(user_id)
        return UserRef(id=user.id, username=user.username) if user is not None else None

    async def get_by_ids(self, user_ids: list[str]) -> dict[str, User]:
        if not user_ids:
            return {}
        items = await self._table.batch_get_item(
            [(f"USER#{uid}", "PROFILE") for uid in dict.fromkeys(user_ids)]
        )
        return {item["id"]: _user_from_item(item) for item in items}

    async def get_by_email(self, email: str) -> User | None:
        sentinel = await self._table.get_item(f"EMAIL#{email.lower()}", "USER")
        if sentinel is None:
            return None
        return await self.get_by_id(sentinel["user_id"])

    async def get_by_username(self, username: str) -> User | None:
        sentinel = await self._table.get_item(f"USERNAME#{username.lower()}", "USER")
        if sentinel is None:
            return None
        return await self.get_by_id(sentinel["user_id"])

    async def add(self, user: User) -> User:
        items = [
            {
                "PK": f"USER#{user.id}",
                "SK": "PROFILE",
                "id": user.id,
                "email": user.email,
                "username": user.username,
                "password_hash": user.password_hash,
                "created_at": _iso(user.created_at),
            },
            {
                "PK": f"EMAIL#{user.email.lower()}",
                "SK": "USER",
                "user_id": user.id,
            },
            {
                "PK": f"USERNAME#{user.username.lower()}",
                "SK": "USER",
                "user_id": user.id,
            },
        ]
        try:
            await self._table.transact_put_unique(items)
        except ConditionalCheckFailedError as exc:
            raise AlreadyExistsError("El email o username ya está registrado") from exc
        return user


class DynamoPostRepository:
    def __init__(self, table: DynamoTableProtocol) -> None:
        self._table = table

    async def get(self, post_id: str) -> Post | None:
        item = await self._table.get_item(f"POST#{post_id}", "META")
        return _post_from_item(item) if item is not None else None

    async def add(self, post: Post) -> Post:
        sort_key = f"{_iso(post.created_at)}#{post.id}"
        item = {
            "PK": f"POST#{post.id}",
            "SK": "META",
            "GSI1PK": "FEED#ALL",
            "GSI1SK": sort_key,
            "GSI2PK": f"FEED#{post.post_type}",
            "GSI2SK": sort_key,
            "id": post.id,
            "user_id": post.user_id,
            "content": post.content,
            "image_id": post.image_id,
            "product_id": post.product_id,
            "created_at": _iso(post.created_at),
            "post_type": post.post_type,
            "alternative_product_id": post.alternative_product_id,
            "likes_count": int(post.likes_count),
            "comments_count": int(post.comments_count),
        }
        try:
            await self._table.put_item(item, condition_not_exists=True)
        except ConditionalCheckFailedError as exc:
            raise AlreadyExistsError("El post ya existe") from exc
        return post

    async def delete(self, post: Post) -> None:
        pk = f"POST#{post.id}"
        await self._table.delete_item(pk, "META")
        for prefix in ("COMMENT#", "LIKE#"):
            last_sk: str | None = None
            while True:
                items = await self._table.query(
                    pk,
                    sk_prefix=prefix,
                    limit=100,
                    scan_forward=True,
                    exclusive_start_sk=last_sk,
                )
                if not items:
                    break
                for item in items:
                    await self._table.delete_item(pk, str(item["SK"]))
                if len(items) < 100:
                    break
                last_sk = str(items[-1]["SK"])

    async def list_feed(
        self, cursor: CursorKey | None, limit: int, post_type: str | None = None
    ) -> list[Post]:
        start_sk = f"{_iso(cursor[0])}#{cursor[1]}" if cursor is not None else None
        if post_type is not None:
            items = await self._table.query(
                f"FEED#{post_type}",
                index_name="GSI2",
                limit=limit,
                scan_forward=False,
                exclusive_start_sk=start_sk,
            )
        else:
            items = await self._table.query(
                "FEED#ALL",
                index_name="GSI1",
                limit=limit,
                scan_forward=False,
                exclusive_start_sk=start_sk,
            )
        return [_post_from_item(item) for item in items]


class DynamoCommentRepository:
    def __init__(self, table: DynamoTableProtocol) -> None:
        self._table = table

    async def add(self, comment: Comment) -> Comment:
        try:
            await self._table.transact_write_items(
                [
                    {
                        "action": "put",
                        "item": {
                            "PK": f"POST#{comment.post_id}",
                            "SK": f"COMMENT#{_iso(comment.created_at)}#{comment.id}",
                            "id": comment.id,
                            "post_id": comment.post_id,
                            "user_id": comment.user_id,
                            "content": comment.content,
                            "created_at": _iso(comment.created_at),
                        },
                        "condition_not_exists": True,
                    },
                    {
                        "action": "update",
                        "pk": f"POST#{comment.post_id}",
                        "sk": "META",
                        "add_values": {"comments_count": 1},
                        "condition_exists": True,
                    },
                ]
            )
        except ConditionalCheckFailedError as exc:
            raise NotFoundError("El post no existe") from exc
        return comment

    async def list_by_post(
        self, post_id: str, cursor: CursorKey | None, limit: int
    ) -> list[Comment]:
        start_sk = f"COMMENT#{_iso(cursor[0])}#{cursor[1]}" if cursor is not None else None
        items = await self._table.query(
            f"POST#{post_id}",
            sk_prefix="COMMENT#",
            limit=limit,
            scan_forward=False,
            exclusive_start_sk=start_sk,
        )
        return [_comment_from_item(item) for item in items]

    async def count_by_posts(self, post_ids: list[str]) -> dict[str, int]:
        if not post_ids:
            return {}
        items = await self._table.batch_get_item(
            [(f"POST#{pid}", "META") for pid in dict.fromkeys(post_ids)]
        )
        return {item["id"]: int(item.get("comments_count", 0)) for item in items}


class DynamoLikeRepository:
    def __init__(self, table: DynamoTableProtocol) -> None:
        self._table = table

    async def add(self, like: Like) -> None:
        try:
            await self._table.transact_write_items(
                [
                    {
                        "action": "put",
                        "item": {
                            "PK": f"POST#{like.post_id}",
                            "SK": f"LIKE#{like.user_id}",
                            "user_id": like.user_id,
                            "post_id": like.post_id,
                            "created_at": _iso(like.created_at),
                        },
                        "condition_not_exists": True,
                    },
                    {
                        "action": "update",
                        "pk": f"POST#{like.post_id}",
                        "sk": "META",
                        "add_values": {"likes_count": 1},
                        "condition_exists": True,
                    },
                ]
            )
        except ConditionalCheckFailedError:
            return

    async def remove(self, user_id: str, post_id: str) -> None:
        try:
            await self._table.transact_write_items(
                [
                    {
                        "action": "delete",
                        "pk": f"POST#{post_id}",
                        "sk": f"LIKE#{user_id}",
                        "condition_exists": True,
                    },
                    {
                        "action": "update",
                        "pk": f"POST#{post_id}",
                        "sk": "META",
                        "add_values": {"likes_count": -1},
                        "condition_exists": True,
                    },
                ]
            )
        except ConditionalCheckFailedError:
            return

    async def count_by_post(self, post_id: str) -> int:
        item = await self._table.get_item(f"POST#{post_id}", "META")
        return int(item.get("likes_count", 0)) if item is not None else 0

    async def count_by_posts(self, post_ids: list[str]) -> dict[str, int]:
        if not post_ids:
            return {}
        items = await self._table.batch_get_item(
            [(f"POST#{pid}", "META") for pid in dict.fromkeys(post_ids)]
        )
        return {item["id"]: int(item.get("likes_count", 0)) for item in items}

    async def liked_post_ids(self, user_id: str, post_ids: list[str]) -> set[str]:
        if not post_ids:
            return set()
        items = await self._table.batch_get_item(
            [(f"POST#{pid}", f"LIKE#{user_id}") for pid in dict.fromkeys(post_ids)]
        )
        return {str(item["post_id"]) for item in items}


class DynamoProductRepository:
    def __init__(self, table: DynamoTableProtocol) -> None:
        self._table = table

    async def get(self, product_id: str) -> Product | None:
        item = await self._table.get_item(f"PROD#{product_id}", "META")
        return _product_from_item(item) if item is not None else None

    async def get_by_ids(self, product_ids: list[str]) -> dict[str, Product]:
        if not product_ids:
            return {}
        items = await self._table.batch_get_item(
            [(f"PROD#{pid}", "META") for pid in dict.fromkeys(product_ids)]
        )
        return {item["id"]: _product_from_item(item) for item in items}

    async def get_by_fingerprint(self, fingerprint: str) -> Product | None:
        sentinel = await self._table.get_item(f"FP#{fingerprint}", "PROD")
        if sentinel is None:
            return None
        return await self.get(sentinel["product_id"])

    async def get_by_barcode(self, barcode: str) -> Product | None:
        sentinel = await self._table.get_item(f"BARCODE#{barcode}", "PROD")
        if sentinel is None:
            return None
        return await self.get(sentinel["product_id"])

    async def add(self, product: Product) -> Product:
        sort_key = f"{_iso(product.created_at)}#{product.id}"
        score_key = f"{(product.score or 0):03d}#{product.id}"
        item: dict[str, Any] = {
            "PK": f"PROD#{product.id}",
            "SK": "META",
            "GSI1PK": "PROD#ALL",
            "GSI1SK": sort_key,
            "id": product.id,
            "analysis_count": int(product.analysis_count),
            "verification_status": product.verification_status,
            "payload": _product_to_payload(product),
        }
        if product.category:
            item["GSI3PK"] = f"CAT#{product.category}"
            item["GSI3SK"] = score_key
        unique_items = [item]
        if product.fingerprint:
            unique_items.append(
                {
                    "PK": f"FP#{product.fingerprint}",
                    "SK": "PROD",
                    "product_id": product.id,
                }
            )
        if product.barcode:
            unique_items.append(
                {
                    "PK": f"BARCODE#{product.barcode}",
                    "SK": "PROD",
                    "product_id": product.id,
                }
            )
        try:
            await self._table.transact_put_unique(unique_items)
        except ConditionalCheckFailedError as exc:
            raise AlreadyExistsError("El producto ya fue analizado") from exc

        tokens = _tokenize(f"{product.name} {product.brand or ''}")
        if tokens:
            token_items = [
                {
                    "PK": f"TOKEN#{tok}",
                    "SK": sort_key,
                    "product_id": product.id,
                }
                for tok in tokens
            ]
            await self._table.batch_write_items(token_items)
        return product

    async def search(
        self, query: str | None, cursor: CursorKey | None, limit: int
    ) -> list[Product]:
        start_sk = f"{_iso(cursor[0])}#{cursor[1]}" if cursor is not None else None
        cleaned = (query or "").strip().lower()
        if not cleaned:
            items = await self._table.query(
                "PROD#ALL",
                index_name="GSI1",
                limit=limit,
                scan_forward=False,
                exclusive_start_sk=start_sk,
            )
            return [_product_from_item(item) for item in items]

        all_words = _TOKEN_RE.findall(cleaned)
        if not all_words:
            return []
        filtered_words = [w for w in all_words if w not in _STOPWORDS]
        words = filtered_words or all_words
        token_key = max(words, key=len)
        token_items = await self._table.query(
            f"TOKEN#{token_key}",
            limit=max(limit * 3, 50),
            scan_forward=False,
            exclusive_start_sk=start_sk,
        )
        ids = list(dict.fromkeys(str(x["product_id"]) for x in token_items))
        products_map = await self.get_by_ids(ids)
        results: list[Product] = []
        for pid in ids:
            product = products_map.get(pid)
            if product is None:
                continue
            haystack = f"{product.name} {product.brand or ''}".lower()
            if cleaned in haystack:
                results.append(product)
                if len(results) >= limit:
                    break
        return results

    async def list_alternatives(
        self, category: str, min_score: int, exclude_product_id: str, limit: int
    ) -> list[Product]:
        items = await self._table.query(
            f"CAT#{category}",
            index_name="GSI3",
            limit=limit + 5,
            scan_forward=False,
        )
        results: list[Product] = []
        for item in items:
            product = _product_from_item(item)
            if product.id == exclude_product_id:
                continue
            if product.score is None or product.score < min_score:
                continue
            results.append(product)
            if len(results) >= limit:
                break
        return results

    async def update_verification_status(self, product_id: str, status: str) -> None:
        await self._table.update_item(
            f"PROD#{product_id}",
            "META",
            set_values={"verification_status": status},
        )

    async def bump_analysis_count(self, product_id: str) -> None:
        await self._table.update_item(
            f"PROD#{product_id}",
            "META",
            add_values={"analysis_count": 1},
        )


class DynamoProductVerificationRepository:
    def __init__(self, table: DynamoTableProtocol) -> None:
        self._table = table

    async def upsert(
        self, verification: ProductVerification
    ) -> ProductVerification:
        await self._table.put_item(
            {
                "PK": f"PROD#{verification.product_id}",
                "SK": f"VERIF#{verification.user_id}",
                "user_id": verification.user_id,
                "product_id": verification.product_id,
                "verdict": verification.verdict,
                "notes": verification.notes,
                "suggested_correction": json.dumps(verification.suggested_correction)
                if verification.suggested_correction is not None
                else None,
                "created_at": _iso(verification.created_at),
            }
        )
        return verification

    async def get_summary(
        self, product_id: str, user_id: str | None = None
    ) -> VerificationSummary:
        pk = f"PROD#{product_id}"
        confirms = 0
        disputes = 0
        user_verdict: str | None = None
        last_sk: str | None = None
        page_size = 200
        while True:
            items = await self._table.query(
                pk,
                sk_prefix="VERIF#",
                limit=page_size,
                scan_forward=True,
                exclusive_start_sk=last_sk,
            )
            if not items:
                break
            for item in items:
                if item.get("verdict") == "confirm":
                    confirms += 1
                else:
                    disputes += 1
                if user_id is not None and item.get("user_id") == user_id:
                    user_verdict = item.get("verdict")
            if len(items) < page_size:
                break
            last_sk = str(items[-1]["SK"])
        status = "unverified"
        if disputes >= 2:
            status = "disputed"
        elif confirms >= 3:
            status = "community_verified"
        return VerificationSummary(
            status=status,
            confirms_count=confirms,
            disputes_count=disputes,
            user_verdict=user_verdict,
        )


class DynamoAnalysisJobRepository:
    def __init__(self, table: DynamoTableProtocol) -> None:
        self._table = table

    def _job_from_item(self, item: dict[str, Any]) -> AnalysisJob:
        raw_candidates = json.loads(item.get("candidate_products", "[]"))
        return AnalysisJob(
            id=item["id"],
            user_id=item["user_id"],
            status=item["status"],
            image_id=item["image_id"],
            barcode=item.get("barcode"),
            result_product_id=item.get("result_product_id"),
            candidate_products=tuple(
                VisualCandidate(
                    product_id=c["product_id"],
                    name=c["name"],
                    brand=c.get("brand"),
                    score=c.get("score"),
                    classification=c.get("classification"),
                    similarity=float(c["similarity"]),
                    image_id=c.get("image_id"),
                )
                for c in raw_candidates
            ),
            ocr_provider=item.get("ocr_provider"),
            latency_ms=item.get("latency_ms"),
            error_code=item.get("error_code"),
            created_at=_parse_iso(item["created_at"]),
            updated_at=_parse_iso(item["updated_at"]),
        )

    async def add(self, job: AnalysisJob) -> AnalysisJob:
        await self._table.put_item(
            {
                "PK": f"JOB#{job.id}",
                "SK": "META",
                "id": job.id,
                "user_id": job.user_id,
                "status": job.status,
                "image_id": job.image_id,
                "barcode": job.barcode,
                "result_product_id": job.result_product_id,
                "candidate_products": json.dumps(
                    [
                        {
                            "product_id": c.product_id,
                            "name": c.name,
                            "brand": c.brand,
                            "score": c.score,
                            "classification": c.classification,
                            "similarity": c.similarity,
                            "image_id": c.image_id,
                        }
                        for c in job.candidate_products
                    ]
                ),
                "ocr_provider": job.ocr_provider,
                "latency_ms": job.latency_ms,
                "error_code": job.error_code,
                "created_at": _iso(job.created_at),
                "updated_at": _iso(job.updated_at),
                "ttl": int(time.time()) + _JOB_TTL_SECONDS,
            }
        )
        return job

    async def get(self, job_id: str) -> AnalysisJob | None:
        item = await self._table.get_item(f"JOB#{job_id}", "META")
        return self._job_from_item(item) if item is not None else None

    async def update_status(
        self,
        job_id: str,
        status: str,
        updated_at: datetime,
        *,
        result_product_id: str | None = None,
        candidate_products: tuple[VisualCandidate, ...] | None = None,
        ocr_provider: str | None = None,
        latency_ms: int | None = None,
        error_code: str | None = None,
    ) -> AnalysisJob | None:
        values: dict[str, Any] = {"status": status, "updated_at": _iso(updated_at)}
        if result_product_id is not None:
            values["result_product_id"] = result_product_id
        if candidate_products is not None:
            values["candidate_products"] = json.dumps(
                [
                    {
                        "product_id": c.product_id,
                        "name": c.name,
                        "brand": c.brand,
                        "score": c.score,
                        "classification": c.classification,
                        "similarity": c.similarity,
                        "image_id": c.image_id,
                    }
                    for c in candidate_products
                ]
            )
        if ocr_provider is not None:
            values["ocr_provider"] = ocr_provider
        if latency_ms is not None:
            values["latency_ms"] = latency_ms
        if error_code is not None:
            values["error_code"] = error_code
        updated = await self._table.update_item(f"JOB#{job_id}", "META", set_values=values)
        return self._job_from_item(updated) if updated is not None else None
