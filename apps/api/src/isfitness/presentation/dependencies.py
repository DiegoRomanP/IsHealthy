"""DI con FastAPI Depends: session, repos, adaptadores y casos de uso.

Ningún router instancia un adaptador directamente (.docs/architecture/overview.md §5).
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from isfitness.application.errors import UnauthorizedError
from isfitness.application.use_cases.analyze_product_photo import AnalyzeProductPhoto
from isfitness.application.use_cases.confirm_visual_match import ConfirmVisualMatch
from isfitness.application.use_cases.create_comment import CreateComment
from isfitness.application.use_cases.create_post import CreatePost
from isfitness.application.use_cases.delete_post import DeletePost
from isfitness.application.use_cases.get_analysis_job import GetAnalysisJob
from isfitness.application.use_cases.get_feed import GetFeed
from isfitness.application.use_cases.get_image import GetImage
from isfitness.application.use_cases.get_me import GetMe
from isfitness.application.use_cases.get_post import GetPost
from isfitness.application.use_cases.get_product import GetProduct
from isfitness.application.use_cases.get_product_alternatives import (
    GetProductAlternatives,
)
from isfitness.application.use_cases.like_post import LikePost
from isfitness.application.use_cases.list_comments import ListComments
from isfitness.application.use_cases.login_user import LoginUser
from isfitness.application.use_cases.register_user import RegisterUser
from isfitness.application.use_cases.score_product import ScoreProduct
from isfitness.application.use_cases.search_products import SearchProducts
from isfitness.application.use_cases.unlike_post import UnlikePost
from isfitness.application.use_cases.upload_image import UploadImage
from isfitness.application.use_cases.verify_product import VerifyProduct
from isfitness.domain.entities.user import UserRef
from isfitness.domain.ports.cache import AnalysisCache, FeedCache
from isfitness.domain.ports.clock import Clock
from isfitness.domain.ports.extractor import ProductExtractor
from isfitness.domain.ports.hasher import PasswordHasher
from isfitness.domain.ports.job_queue import AnalysisJobQueue
from isfitness.domain.ports.repositories import (
    AnalysisJobRepository,
    CommentRepository,
    IngredientRepository,
    LikeRepository,
    PostRepository,
    ProductRepository,
    ProductVerificationRepository,
    UserRepository,
)
from isfitness.domain.ports.storage import (
    IdempotencyStore,
    ImageStorage,
    PostImageStorage,
)
from isfitness.domain.ports.token import TokenService
from isfitness.domain.ports.visual_index import VisualIndexRepository
from isfitness.infrastructure.auth.clock import SystemClock
from isfitness.infrastructure.auth.hasher import PasslibPasswordHasher
from isfitness.infrastructure.auth.token import JoseTokenService
from isfitness.infrastructure.cache.analysis_cache import RedisAnalysisCache
from isfitness.infrastructure.cache.feed_cache import RedisFeedCache
from isfitness.infrastructure.cache.ingredient_cache import (
    CachedIngredientRepository,
    IngredientTableCache,
)
from isfitness.infrastructure.config import Settings, get_settings
from isfitness.infrastructure.metrics import get_metrics_registry
from isfitness.infrastructure.persistence.dynamodb import (
    Boto3DynamoTable,
    DynamoAnalysisCache,
    DynamoAnalysisJobRepository,
    DynamoCommentRepository,
    DynamoIdempotencyStore,
    DynamoLikeRepository,
    DynamoMediaRegistry,
    DynamoPostRepository,
    DynamoProductRepository,
    DynamoProductVerificationRepository,
    DynamoTableProtocol,
    DynamoUserRepository,
)
from isfitness.infrastructure.persistence.dynamodb.stores import NoOpFeedCache
from isfitness.infrastructure.persistence.engine import get_session_factory
from isfitness.infrastructure.persistence.job_repository import (
    SqlAlchemyAnalysisJobRepository,
)
from isfitness.infrastructure.persistence.repositories import (
    SqlAlchemyCommentRepository,
    SqlAlchemyIngredientRepository,
    SqlAlchemyLikeRepository,
    SqlAlchemyPostRepository,
    SqlAlchemyProductRepository,
    SqlAlchemyUserRepository,
)
from isfitness.infrastructure.persistence.static_ingredient_repository import (
    StaticIngredientRepository,
)
from isfitness.infrastructure.persistence.verification_repository import (
    SqlAlchemyProductVerificationRepository,
)
from isfitness.infrastructure.persistence.visual_repository import (
    SqlAlchemyVisualIndexRepository,
)
from isfitness.infrastructure.queue.redis_job_queue import RedisAnalysisJobQueue
from isfitness.infrastructure.queue.sqs_job_queue import SqsAnalysisJobQueue
from isfitness.infrastructure.storage.minio_storage import MinioStorage
from isfitness.infrastructure.storage.s3_presigned_storage import S3PresignedStorage
from isfitness.infrastructure.vision.fake_extractor import FakeGeminiExtractor
from isfitness.infrastructure.vision.free_ocr_adapter import FreeOcrProductExtractor
from isfitness.infrastructure.vision.gemini_client import GeminiVisionClient

_bearer_scheme = HTTPBearer(auto_error=False)


def get_settings_dep() -> Settings:
    return get_settings()


async def get_db(
    settings: Settings = Depends(get_settings_dep),
) -> AsyncIterator[AsyncSession | None]:
    if settings.db_backend == "dynamodb":
        yield None
        return
    async with get_session_factory()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@lru_cache
def _get_dynamo_table_singleton() -> DynamoTableProtocol:
    settings = get_settings()
    return Boto3DynamoTable(
        settings.dynamodb_table,
        region_name=settings.aws_region,
        endpoint_url=settings.dynamodb_endpoint or None,
    )


def get_dynamo_table(
    settings: Settings = Depends(get_settings_dep),
) -> DynamoTableProtocol | None:
    if not isinstance(settings, Settings):
        settings = get_settings()
    if settings.db_backend != "dynamodb":
        return None
    return _get_dynamo_table_singleton()


def get_media_registry(
    settings: Settings = Depends(get_settings_dep),
    table: DynamoTableProtocol | None = Depends(get_dynamo_table),
) -> DynamoMediaRegistry | None:
    if settings.db_backend != "dynamodb":
        return None
    assert table is not None
    return DynamoMediaRegistry(table)


def get_idempotency_store(
    settings: Settings = Depends(get_settings_dep),
    table: DynamoTableProtocol | None = Depends(get_dynamo_table),
) -> IdempotencyStore | None:
    if settings.db_backend != "dynamodb":
        return None
    assert table is not None
    return DynamoIdempotencyStore(table)


def get_user_repo(
    db: AsyncSession | None = Depends(get_db),
    table: DynamoTableProtocol | None = Depends(get_dynamo_table),
    settings: Settings = Depends(get_settings_dep),
) -> UserRepository:
    if settings.db_backend == "dynamodb":
        assert table is not None
        return DynamoUserRepository(table)
    assert db is not None
    return SqlAlchemyUserRepository(db)


def get_post_repo(
    db: AsyncSession | None = Depends(get_db),
    table: DynamoTableProtocol | None = Depends(get_dynamo_table),
    settings: Settings = Depends(get_settings_dep),
) -> PostRepository:
    if settings.db_backend == "dynamodb":
        assert table is not None
        return DynamoPostRepository(table)
    assert db is not None
    return SqlAlchemyPostRepository(db)


def get_comment_repo(
    db: AsyncSession | None = Depends(get_db),
    table: DynamoTableProtocol | None = Depends(get_dynamo_table),
    settings: Settings = Depends(get_settings_dep),
) -> CommentRepository:
    if settings.db_backend == "dynamodb":
        assert table is not None
        return DynamoCommentRepository(table)
    assert db is not None
    return SqlAlchemyCommentRepository(db)


def get_like_repo(
    db: AsyncSession | None = Depends(get_db),
    table: DynamoTableProtocol | None = Depends(get_dynamo_table),
    settings: Settings = Depends(get_settings_dep),
) -> LikeRepository:
    if settings.db_backend == "dynamodb":
        assert table is not None
        return DynamoLikeRepository(table)
    assert db is not None
    return SqlAlchemyLikeRepository(db)


def get_product_repo(
    db: AsyncSession | None = Depends(get_db),
    table: DynamoTableProtocol | None = Depends(get_dynamo_table),
    settings: Settings = Depends(get_settings_dep),
) -> ProductRepository:
    if settings.db_backend == "dynamodb":
        assert table is not None
        return DynamoProductRepository(table)
    assert db is not None
    return SqlAlchemyProductRepository(db)


def get_visual_index_repo(
    db: AsyncSession | None = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> VisualIndexRepository | None:
    if settings.db_backend == "dynamodb":
        return None
    assert db is not None
    return SqlAlchemyVisualIndexRepository(db)


def get_verification_repo(
    db: AsyncSession | None = Depends(get_db),
    table: DynamoTableProtocol | None = Depends(get_dynamo_table),
    settings: Settings = Depends(get_settings_dep),
) -> ProductVerificationRepository:
    if settings.db_backend == "dynamodb":
        assert table is not None
        return DynamoProductVerificationRepository(table)
    assert db is not None
    return SqlAlchemyProductVerificationRepository(db)


def get_analysis_job_repo(
    db: AsyncSession | None = Depends(get_db),
    table: DynamoTableProtocol | None = Depends(get_dynamo_table),
    settings: Settings = Depends(get_settings_dep),
) -> AnalysisJobRepository:
    if settings.db_backend == "dynamodb":
        assert table is not None
        return DynamoAnalysisJobRepository(table)
    assert db is not None
    return SqlAlchemyAnalysisJobRepository(db)


@lru_cache
def _get_analysis_job_queue_singleton() -> RedisAnalysisJobQueue:
    return RedisAnalysisJobQueue(get_settings().redis_url)


@lru_cache
def _get_sqs_job_queue_singleton(
    queue_url: str, region_name: str
) -> SqsAnalysisJobQueue:
    return SqsAnalysisJobQueue(queue_url=queue_url, region_name=region_name)


def get_analysis_job_queue(
    settings: Settings = Depends(get_settings_dep),
) -> AnalysisJobQueue:
    if settings.db_backend == "dynamodb" or settings.sqs_queue_url:
        return _get_sqs_job_queue_singleton(
            settings.sqs_queue_url, settings.aws_region
        )
    return _get_analysis_job_queue_singleton()


@lru_cache
def _get_ingredient_table_cache_singleton() -> IngredientTableCache:
    return IngredientTableCache()


def get_ingredient_table_cache() -> IngredientTableCache:
    return _get_ingredient_table_cache_singleton()


def get_ingredient_repo(
    db: AsyncSession | None = Depends(get_db),
    cache: IngredientTableCache = Depends(get_ingredient_table_cache),
    settings: Settings = Depends(get_settings_dep),
) -> IngredientRepository:
    if settings.db_backend == "dynamodb":
        return StaticIngredientRepository()
    assert db is not None
    return CachedIngredientRepository(SqlAlchemyIngredientRepository(db), cache)


@lru_cache
def _get_feed_cache_singleton() -> RedisFeedCache:
    return RedisFeedCache(get_settings().redis_url)


def get_feed_cache(
    settings: Settings = Depends(get_settings_dep),
) -> FeedCache:
    if settings.db_backend == "dynamodb":
        return NoOpFeedCache()
    return _get_feed_cache_singleton()


@lru_cache
def _get_analysis_cache_singleton() -> RedisAnalysisCache:
    return RedisAnalysisCache(get_settings().redis_url)


def get_analysis_cache(
    settings: Settings = Depends(get_settings_dep),
    table: DynamoTableProtocol | None = Depends(get_dynamo_table),
) -> AnalysisCache:
    if settings.db_backend == "dynamodb":
        assert table is not None
        return DynamoAnalysisCache(table)
    return _get_analysis_cache_singleton()


@lru_cache
def _get_extractor_singleton() -> ProductExtractor:
    settings = get_settings()
    if settings.ocr_mode == "fake":
        return FakeGeminiExtractor()
    if settings.gemini_api_key:
        return GeminiVisionClient(settings.gemini_api_key, settings.gemini_model)
    if settings.ocr_mode == "free":
        return FreeOcrProductExtractor(
            vlm_endpoint=settings.ocr_vlm_endpoint,
            vlm_model=settings.ocr_vlm_model,
        )
    return FakeGeminiExtractor()


def get_extractor() -> ProductExtractor:
    return _get_extractor_singleton()


@lru_cache
def _get_minio_storage_singleton() -> MinioStorage:
    settings = get_settings()
    endpoint = settings.s3_endpoint
    host = endpoint.split("://", 1)[-1]
    return MinioStorage(
        endpoint=host,
        access_key=settings.s3_access_key,
        secret_key=settings.s3_secret_key,
        bucket=settings.s3_bucket,
        secure=endpoint.startswith("https"),
    )


def _build_s3_storage(
    settings: Settings,
    media_registry: DynamoMediaRegistry | None,
) -> S3PresignedStorage:
    return S3PresignedStorage(
        bucket=settings.s3_bucket,
        cloudfront_domain=settings.cloudfront_domain,
        region_name=settings.aws_region,
        media_registry=media_registry,
    )


def get_storage(
    settings: Settings = Depends(get_settings_dep),
    media_registry: DynamoMediaRegistry | None = Depends(get_media_registry),
) -> ImageStorage:
    if settings.db_backend == "dynamodb":
        return _build_s3_storage(settings, media_registry)
    return _get_minio_storage_singleton()


def get_post_image_storage(
    settings: Settings = Depends(get_settings_dep),
    media_registry: DynamoMediaRegistry | None = Depends(get_media_registry),
) -> PostImageStorage:
    if settings.db_backend == "dynamodb":
        return _build_s3_storage(settings, media_registry)
    return _get_minio_storage_singleton()


def get_hasher() -> PasswordHasher:
    return PasslibPasswordHasher()


def get_clock() -> Clock:
    return SystemClock()


def get_token_service(settings: Settings = Depends(get_settings_dep)) -> TokenService:
    return JoseTokenService(
        secret=settings.jwt_secret,
        expire_days=settings.access_token_expire_days,
    )


def get_token_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    tokens: TokenService = Depends(get_token_service),
) -> str:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Token requerido")
    user_id = tokens.decode_user_id(credentials.credentials)
    if user_id is None:
        raise UnauthorizedError("Token inválido o expirado")
    return user_id


async def get_current_user(
    user_id: str = Depends(get_token_user_id),
    users: UserRepository = Depends(get_user_repo),
) -> UserRef:
    user = await users.get_ref_by_id(user_id)
    if user is None:
        raise UnauthorizedError("Token inválido o expirado")
    return user


def get_register_user(
    users: UserRepository = Depends(get_user_repo),
    hasher: PasswordHasher = Depends(get_hasher),
    tokens: TokenService = Depends(get_token_service),
    clock: Clock = Depends(get_clock),
) -> RegisterUser:
    return RegisterUser(users, hasher, tokens, clock)


def get_login_user(
    users: UserRepository = Depends(get_user_repo),
    hasher: PasswordHasher = Depends(get_hasher),
    tokens: TokenService = Depends(get_token_service),
) -> LoginUser:
    return LoginUser(users, hasher, tokens)


def get_get_me(users: UserRepository = Depends(get_user_repo)) -> GetMe:
    return GetMe(users)


def get_create_post(
    posts: PostRepository = Depends(get_post_repo),
    products: ProductRepository = Depends(get_product_repo),
    images: PostImageStorage = Depends(get_post_image_storage),
    feed_cache: FeedCache = Depends(get_feed_cache),
    clock: Clock = Depends(get_clock),
    idempotency: IdempotencyStore | None = Depends(get_idempotency_store),
) -> CreatePost:
    return CreatePost(
        posts, products, images, feed_cache, clock, idempotency=idempotency
    )


def get_get_post(
    posts: PostRepository = Depends(get_post_repo),
    users: UserRepository = Depends(get_user_repo),
    comments: CommentRepository = Depends(get_comment_repo),
    likes: LikeRepository = Depends(get_like_repo),
    products: ProductRepository = Depends(get_product_repo),
) -> GetPost:
    return GetPost(posts, users, comments, likes, products)


def get_delete_post(
    posts: PostRepository = Depends(get_post_repo),
    feed_cache: FeedCache = Depends(get_feed_cache),
    images: PostImageStorage = Depends(get_post_image_storage),
) -> DeletePost:
    return DeletePost(posts, feed_cache, images=images)


def get_get_feed(
    posts: PostRepository = Depends(get_post_repo),
    users: UserRepository = Depends(get_user_repo),
    comments: CommentRepository = Depends(get_comment_repo),
    likes: LikeRepository = Depends(get_like_repo),
    products: ProductRepository = Depends(get_product_repo),
    feed_cache: FeedCache = Depends(get_feed_cache),
    settings: Settings = Depends(get_settings_dep),
) -> GetFeed:
    return GetFeed(
        posts,
        users,
        comments,
        likes,
        products,
        feed_cache,
        use_denormalized_counts=(settings.db_backend == "dynamodb"),
    )


def get_list_comments(
    posts: PostRepository = Depends(get_post_repo),
    comments: CommentRepository = Depends(get_comment_repo),
    users: UserRepository = Depends(get_user_repo),
) -> ListComments:
    return ListComments(posts, comments, users)


def get_create_comment(
    posts: PostRepository = Depends(get_post_repo),
    comments: CommentRepository = Depends(get_comment_repo),
    feed_cache: FeedCache = Depends(get_feed_cache),
    clock: Clock = Depends(get_clock),
    idempotency: IdempotencyStore | None = Depends(get_idempotency_store),
    settings: Settings = Depends(get_settings_dep),
) -> CreateComment:
    return CreateComment(
        posts,
        comments,
        feed_cache,
        clock,
        idempotency=idempotency,
        invalidate_feed=(settings.db_backend != "dynamodb"),
    )


def get_like_post(
    posts: PostRepository = Depends(get_post_repo),
    likes: LikeRepository = Depends(get_like_repo),
    feed_cache: FeedCache = Depends(get_feed_cache),
    clock: Clock = Depends(get_clock),
    settings: Settings = Depends(get_settings_dep),
) -> LikePost:
    return LikePost(
        posts,
        likes,
        feed_cache,
        clock,
        invalidate_feed=(settings.db_backend != "dynamodb"),
    )


def get_unlike_post(
    posts: PostRepository = Depends(get_post_repo),
    likes: LikeRepository = Depends(get_like_repo),
    feed_cache: FeedCache = Depends(get_feed_cache),
    settings: Settings = Depends(get_settings_dep),
) -> UnlikePost:
    return UnlikePost(
        posts,
        likes,
        feed_cache,
        invalidate_feed=(settings.db_backend != "dynamodb"),
    )


def get_score_product(
    ingredients: IngredientRepository = Depends(get_ingredient_repo),
) -> ScoreProduct:
    return ScoreProduct(ingredients)


def get_analyze_product_photo(
    extractor: ProductExtractor = Depends(get_extractor),
    ingredients: IngredientRepository = Depends(get_ingredient_repo),
    products: ProductRepository = Depends(get_product_repo),
    storage: ImageStorage = Depends(get_storage),
    analysis_cache: AnalysisCache = Depends(get_analysis_cache),
    clock: Clock = Depends(get_clock),
    visual_index: VisualIndexRepository | None = Depends(get_visual_index_repo),
    jobs: AnalysisJobRepository = Depends(get_analysis_job_repo),
    job_queue: AnalysisJobQueue = Depends(get_analysis_job_queue),
    settings: Settings = Depends(get_settings_dep),
) -> AnalyzeProductPhoto:
    registry = get_metrics_registry()
    return AnalyzeProductPhoto(
        extractor,
        ingredients,
        products,
        storage,
        analysis_cache,
        clock,
        visual_index=visual_index,
        jobs=jobs,
        job_queue=job_queue,
        cloud_timeout_s=settings.analysis_cloud_timeout_s,
        visual_high_threshold=settings.visual_high_threshold,
        visual_candidate_threshold=settings.visual_candidate_threshold,
        on_stage_complete=registry.record_analysis_stage,
        on_claim_alert=registry.record_claim_alert,
    )


def get_confirm_visual_match(
    jobs: AnalysisJobRepository = Depends(get_analysis_job_repo),
    products: ProductRepository = Depends(get_product_repo),
    job_queue: AnalysisJobQueue = Depends(get_analysis_job_queue),
    clock: Clock = Depends(get_clock),
) -> ConfirmVisualMatch:
    return ConfirmVisualMatch(jobs, products, job_queue, clock)


def get_get_product(
    products: ProductRepository = Depends(get_product_repo),
) -> GetProduct:
    return GetProduct(products)


def get_search_products(
    products: ProductRepository = Depends(get_product_repo),
) -> SearchProducts:
    return SearchProducts(products)


def get_upload_image(
    storage: PostImageStorage = Depends(get_post_image_storage),
) -> UploadImage:
    return UploadImage(storage)


def get_get_image(
    storage: PostImageStorage = Depends(get_post_image_storage),
) -> GetImage:
    return GetImage(storage)


def get_verify_product(
    products: ProductRepository = Depends(get_product_repo),
    verifications: ProductVerificationRepository = Depends(get_verification_repo),
    clock: Clock = Depends(get_clock),
) -> VerifyProduct:
    return VerifyProduct(products, verifications, clock)


def get_get_product_alternatives(
    products: ProductRepository = Depends(get_product_repo),
) -> GetProductAlternatives:
    return GetProductAlternatives(products)


def get_get_analysis_job(
    jobs: AnalysisJobRepository = Depends(get_analysis_job_repo),
) -> GetAnalysisJob:
    return GetAnalysisJob(jobs)
