"""Rate limiting real con contadores Redis (docs/api.md §2: 429 RATE_LIMITED).

Límites del contrato:
- POST /api/v1/analysis → 10/hora por usuario (id del JWT `sub`; si el
  token falta o es inválido se cuenta por IP, que acabará en 401 igualmente).
- POST /api/v1/auth/register y /api/v1/auth/login → 30/hora por IP.

Ventana fija de 1 hora (`epoch // 3600`) con INCR + EXPIRE en Redis.
Degradación (fail-open): si Redis no responde, la petición pasa y se
registra un warning — el limitador caído no debe tumbar la API.

Respuesta 429 con el shape estándar `{detail, code:"RATE_LIMITED"}` y
cabecera `Retry-After` (segundos hasta el reinicio de la ventana).
"""
from __future__ import annotations

import logging
import time

import redis.asyncio as aioredis
from jose import JWTError
from jose import jwt as jose_jwt
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger("isfitness.rate_limit")

_WINDOW_SECONDS = 3600
_ANALYSIS_LIMIT_PER_HOUR = 10  # docs/api.md §9: 10 análisis/hora por usuario
_AUTH_LIMIT_PER_HOUR = 30  # docs/api.md: register+login 30/hora por IP
_AUTH_PATHS = frozenset({"/api/v1/auth/register", "/api/v1/auth/login"})


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, redis_url: str, jwt_secret: str) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self._redis = aioredis.from_url(redis_url, decode_responses=False)
        self._jwt_secret = jwt_secret

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        path = request.url.path
        method = request.method
        if method == "POST" and path == "/api/v1/analysis":
            identity = self._bearer_user_id(request) or self._client_ip(request)
            allowed = await self._allow("analysis", identity, _ANALYSIS_LIMIT_PER_HOUR)
            if not allowed:
                return self._limited_response(
                    "Límite de 10 análisis por hora alcanzado."
                )
        elif method == "POST" and path in _AUTH_PATHS:
            identity = self._client_ip(request)
            allowed = await self._allow("auth", identity, _AUTH_LIMIT_PER_HOUR)
            if not allowed:
                return self._limited_response(
                    "Límite de 30 peticiones de autenticación por hora alcanzado."
                )
        return await call_next(request)

    def _client_ip(self, request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def _bearer_user_id(self, request: Request) -> str | None:
        header = request.headers.get("Authorization", "")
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
            count = await self._redis.incr(key)
            if count == 1:
                await self._redis.expire(key, _WINDOW_SECONDS)
        except Exception:
            logger.warning(
                "rate_limit: Redis no disponible; petición permitida (fail-open)"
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
