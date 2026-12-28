"""IsFitNess API — punto de entrada (Etapa 2: núcleo social).

Sin create_all: el esquema se gestiona con Alembic (`alembic upgrade head`).
Etapa 6: GZip de respuestas y rate limiting con Redis (fail-open).
"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from isfitness.infrastructure.cache.redis_client import get_redis_client
from isfitness.infrastructure.config import get_settings
from isfitness.infrastructure.metrics import MetricsMiddleware, metrics_registry
from isfitness.infrastructure.persistence.dynamodb import DynamoRateLimitStore
from isfitness.infrastructure.rate_limit import RateLimitMiddleware
from isfitness.presentation.dependencies import get_dynamo_table, get_extractor
from isfitness.presentation.errors import register_exception_handlers
from isfitness.presentation.routers import (
    analysis,
    auth,
    comments,
    explanations,
    feed,
    images,
    likes,
    posts,
    products,
)

@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    # El extractor puede mantener un pool httpx abierto (GeminiVisionClient);
    # se cierra al apagar la API. FakeGeminiExtractor no tiene aclose.
    aclose = getattr(get_extractor(), "aclose", None)
    if callable(aclose):
        await aclose()


app = FastAPI(title="IsFitNess API", lifespan=lifespan)

register_exception_handlers(app)

# El orden de add_middleware es inverso al de ejecución: la primera capa
# añadida es la más interna y la última la más externa.
# RateLimit va dentro de CORS para que los 429 reciban cabeceras CORS y
# el navegador no los convierta en error de red.
_settings = get_settings()
if _settings.db_backend == "dynamodb":
    _dynamo_table = get_dynamo_table()
    assert _dynamo_table is not None
    app.add_middleware(
        RateLimitMiddleware,
        counter_store=DynamoRateLimitStore(_dynamo_table),
        jwt_secret=_settings.jwt_secret,
        trust_x_forwarded_for=_settings.trust_x_forwarded_for,
    )
else:
    app.add_middleware(
        RateLimitMiddleware,
        redis_client=get_redis_client(_settings.redis_url),
        jwt_secret=_settings.jwt_secret,
        trust_x_forwarded_for=_settings.trust_x_forwarded_for,
    )

# Compresión gzip nivel 6 (balance CPU/tamaño) para respuestas >= 1 KB
# (feeds y listados de productos son los payloads JSON más grandes).
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)
app.add_middleware(MetricsMiddleware, registry=metrics_registry)

# Capa más externa: CORS debe envolver también errores de rate limit.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(feed.router, prefix="/api/v1")
app.include_router(posts.router, prefix="/api/v1")
app.include_router(comments.router, prefix="/api/v1")
app.include_router(likes.router, prefix="/api/v1")
app.include_router(analysis.router, prefix="/api/v1")
app.include_router(products.router, prefix="/api/v1")
app.include_router(explanations.router, prefix="/api/v1")
app.include_router(images.router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metrics")
def metrics() -> Response:
    return Response(
        content=metrics_registry.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
