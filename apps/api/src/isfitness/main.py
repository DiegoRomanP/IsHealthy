"""IsFitNess API — punto de entrada (Etapa 2: núcleo social).

Sin create_all: el esquema se gestiona con Alembic (`alembic upgrade head`).
Etapa 6: GZip de respuestas y rate limiting con Redis (fail-open).
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from isfitness.infrastructure.config import get_settings
from isfitness.infrastructure.rate_limit import RateLimitMiddleware
from isfitness.presentation.errors import register_exception_handlers
from isfitness.presentation.routers import (
    analysis,
    auth,
    comments,
    feed,
    images,
    likes,
    posts,
    products,
)

app = FastAPI(title="IsFitNess API")

register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Compresión gzip nivel 6 (balance CPU/tamaño) para respuestas >= 1 KB
# (feeds y listados de productos son los payloads JSON más grandes).
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)

# Última añadida = capa más externa: el rate limit corre antes de todo.
_settings = get_settings()
app.add_middleware(
    RateLimitMiddleware,
    redis_url=_settings.redis_url,
    jwt_secret=_settings.jwt_secret,
)

app.include_router(auth.router, prefix="/api/v1")
app.include_router(feed.router, prefix="/api/v1")
app.include_router(posts.router, prefix="/api/v1")
app.include_router(comments.router, prefix="/api/v1")
app.include_router(likes.router, prefix="/api/v1")
app.include_router(analysis.router, prefix="/api/v1")
app.include_router(products.router, prefix="/api/v1")
app.include_router(images.router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
