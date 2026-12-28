"""Rate limiting real con contadores Redis (.docs/backend/api.md §2: 429 RATE_LIMITED).

Límites del contrato:
- POST /api/v1/analysis → 10/hora por usuario (id del JWT `sub`; si el
  token falta o es inválido se cuenta por IP, que acabará en 401 igualmente).
- POST /api/v1/auth/register y /api/v1/auth/login → 30/hora por IP.

Ventana fija de 1 hora (`epoch // 3600`) con INCR + EXPIRE en Redis.
Degradación (fail-open): si Redis no responde, la petición pasa y se
registra un warning — el limitador caído no debe tumbar la API.

Implementación ASGI pura (sin BaseHTTPMiddleware) para no bufferizar
cuerpos multipart y mantener el streaming. Se registra por dentro de
CORSMiddleware: así las respuestas 429 llevan cabeceras CORS.

Respuesta 429 con el shape estándar `{detail, code:"RATE_LIMITED"}` y
cabecera `Retry-After` (segundos hasta el reinicio de la ventana).
"""
from __future__ import annotations

import logging
import time
from typing import Protocol

import redis.asyncio as aioredis
from jose import JWTError
from jose import jwt as jose_jwt
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from isfitness.infrastructure.cache.redis_client import get_redis_client

logger = logging.getLogger("isfitness.rate_limit")


class RateLimitCounterStore(Protocol):
    async def increment(self, key: str, ttl_seconds: int) -> int: ...

_WINDOW_SECONDS = 3600
_ANALYSIS_LIMIT_PER_HOUR = 10
_AUTH_LIMIT_PER_HOUR = 30
_IMAGE_LIMIT_PER_HOUR = 20
_POST_LIMIT_PER_HOUR = 30
_COMMENT_LIMIT_PER_HOUR = 60
_AUTH_PATHS = frozenset({"/api/v1/auth/register", "/api/v1/auth/login"})
_IMAGE_PATHS = frozenset({"/api/v1/images", "/api/v1/images/presign"})


def _header(scope: Scope, name: bytes) -> str | None:
    for key, value in scope.get("headers", ()):
        if key.lower() == name:
            return value.decode("latin-1")
    return None


class RateLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        redis_url: str | None = None,
        jwt_secret: str = "",
        trust_x_forwarded_for: bool = False,
        *,
        redis_client: aioredis.Redis | None = None,
        counter_store: RateLimitCounterStore | None = None,
    ) -> None:
        self.app = app
        self._counter_store = counter_store
        if counter_store is not None:
            self._redis: aioredis.Redis | None = None
        else:
            if redis_client is None:
                if redis_url is None:
                    raise ValueError(
                        "RateLimitMiddleware requiere counter_store, redis_url o redis_client"
                    )
                redis_client = get_redis_client(redis_url)
            self._redis = redis_client
        self._jwt_secret = jwt_secret
        self._trust_x_forwarded_for = trust_x_forwarded_for

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "")
        limited: JSONResponse | None = None
        if method == "POST" and path == "/api/v1/analysis":
            identity = self._bearer_user_id(scope) or self._client_ip(scope)
            allowed = await self._allow("analysis", identity, _ANALYSIS_LIMIT_PER_HOUR)
            if not allowed:
                limited = self._limited_response(
                    "Límite de 10 análisis por hora alcanzado."
                )
        elif method == "POST" and path in _AUTH_PATHS:
            identity = self._client_ip(scope)
            allowed = await self._allow("auth", identity, _AUTH_LIMIT_PER_HOUR)
            if not allowed:
                limited = self._limited_response(
                    "Límite de 30 peticiones de autenticación por hora alcanzado."
                )
        elif method == "POST" and path in _IMAGE_PATHS:
            identity = self._bearer_user_id(scope) or self._client_ip(scope)
            allowed = await self._allow("image", identity, _IMAGE_LIMIT_PER_HOUR)
            if not allowed:
                limited = self._limited_response(
                    "Límite de 20 subidas de imagen por hora alcanzado."
                )
        elif method == "POST" and path == "/api/v1/posts":
            identity = self._bearer_user_id(scope) or self._client_ip(scope)
            allowed = await self._allow("post", identity, _POST_LIMIT_PER_HOUR)
            if not allowed:
                limited = self._limited_response(
                    "Límite de 30 publicaciones por hora alcanzado."
                )
        elif method == "POST" and path.startswith("/api/v1/posts/") and path.endswith("/comments"):
            identity = self._bearer_user_id(scope) or self._client_ip(scope)
            allowed = await self._allow("comment", identity, _COMMENT_LIMIT_PER_HOUR)
            if not allowed:
                limited = self._limited_response(
                    "Límite de 60 comentarios por hora alcanzado."
                )

        if limited is not None:
            await limited(scope, receive, send)
            return
        await self.app(scope, receive, send)

    def _client_ip(self, scope: Scope) -> str:
        if self._trust_x_forwarded_for:
            forwarded = _header(scope, b"x-forwarded-for")
            if forwarded:
                # El proxy confiable añade al final la IP del cliente que lo
                # contactó; los saltos a la izquierda los puede falsificar el
                # cliente y no son confiables.
                hops = [part.strip() for part in forwarded.split(",") if part.strip()]
                if hops:
                    return hops[-1]
        client = scope.get("client")
        return client[0] if client else "unknown"

    def _bearer_user_id(self, scope: Scope) -> str | None:
        header = _header(scope, b"authorization") or ""
        if not header.startswith("Bearer "):
            return None
        token = header[len("Bearer ") :].strip()
        if not token:
            return None
        try:
            claims = jose_jwt.decode(token, self._jwt_secret, algorithms=["HS256"])
        except JWTError:
            return None
        user_id = claims.get("sub")
        return str(user_id) if user_id else None

    async def _allow(self, scope: str, identity: str, limit: int) -> bool:
        window = int(time.time()) // _WINDOW_SECONDS
        key = f"rl:{scope}:{identity}:{window}"
        try:
            if self._counter_store is not None:
                count = await self._counter_store.increment(key, _WINDOW_SECONDS)
            else:
                assert self._redis is not None
                count = await self._redis.incr(key)
                if count == 1:
                    await self._redis.expire(key, _WINDOW_SECONDS)
        except Exception:
            logger.warning(
                "rate_limit: backend de contadores no disponible; petición permitida (fail-open)"
            )
            return True
        return count <= limit

    def _limited_response(self, detail: str) -> JSONResponse:
        now = int(time.time())
        retry_after = _WINDOW_SECONDS - (now % _WINDOW_SECONDS) or 1
        return JSONResponse(
            status_code=429,
            content={"detail": detail, "code": "RATE_LIMITED"},
            headers={"Retry-After": str(retry_after)},
        )
