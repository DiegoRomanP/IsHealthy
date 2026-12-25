"""RateLimitMiddleware ASGI: 429 estándar, trust X-Forwarded-For y fail-open."""
from __future__ import annotations

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from isfitness.infrastructure.rate_limit import RateLimitMiddleware


class _FakeRedis:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.expirations: dict[str, int] = {}
        self.fail = False

    async def incr(self, key: str) -> int:
        if self.fail:
            raise ConnectionError("redis caído")
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    async def expire(self, key: str, seconds: int) -> bool:
        if self.fail:
            raise ConnectionError("redis caído")
        self.expirations[key] = seconds
        return True


def _scope(path: str = "/api/v1/auth/login", headers: list[tuple[bytes, bytes]] | None = None):
    return {
        "type": "http",
        "method": "POST",
        "path": path,
        "headers": headers or [],
        "client": ("10.0.0.1", 12345),
    }


async def _send_request(middleware: RateLimitMiddleware, scope) -> tuple[int, dict, bytes]:
    messages: list[dict] = []

    async def receive() -> dict:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict) -> None:
        messages.append(message)

    await middleware(scope, receive, send)
    start = next(m for m in messages if m["type"] == "http.response.start")
    body = b"".join(
        m.get("body", b"") for m in messages if m["type"] == "http.response.body"
    )
    return start["status"], dict(start["headers"]), body


async def test_no_usa_base_http_middleware():
    assert not issubclass(RateLimitMiddleware, BaseHTTPMiddleware)


async def test_x_forwarded_for_solo_se_usa_si_esta_configurado():
    redis = _FakeRedis()
    called: list[bool] = []

    async def app(scope, receive, send):
        called.append(True)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    headers = [(b"x-forwarded-for", b"203.0.113.7, 198.51.100.9")]
    untrusted = RateLimitMiddleware(
        app, jwt_secret="s", trust_x_forwarded_for=False, redis_client=redis
    )
    trusted = RateLimitMiddleware(
        app, jwt_secret="s", trust_x_forwarded_for=True, redis_client=redis
    )

    assert untrusted._client_ip(_scope(headers=headers)) == "10.0.0.1"
    # Solo se confía en el salto más a la derecha, añadido por el proxy.
    assert trusted._client_ip(_scope(headers=headers)) == "198.51.100.9"


async def test_x_forwarded_for_falsificado_a_la_izquierda_se_ignora():
    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    trusted = RateLimitMiddleware(
        app,
        jwt_secret="s",
        trust_x_forwarded_for=True,
        redis_client=_FakeRedis(),
    )
    # El cliente intenta fijar 1.2.3.4; el proxy confiable añade su IP real.
    headers = [(b"x-forwarded-for", b"1.2.3.4, 203.0.113.7")]
    assert trusted._client_ip(_scope(headers=headers)) == "203.0.113.7"


async def test_limite_login_devuelve_429_con_shape_y_retry_after():
    redis = _FakeRedis()
    app_calls = 0

    async def app(scope, receive, send):
        nonlocal app_calls
        app_calls += 1
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    middleware = RateLimitMiddleware(app, jwt_secret="s", redis_client=redis)
    scope = _scope()
    for _ in range(30):
        status, _, _ = await _send_request(middleware, scope)
        assert status == 200
    status, headers, body = await _send_request(middleware, scope)
    assert status == 429
    assert b'"code":"RATE_LIMITED"' in body
    assert b'"detail"' in body
    assert b"retry-after" in headers
    assert app_calls == 30


async def test_redis_caido_hace_fail_open():
    redis = _FakeRedis()
    redis.fail = True

    async def app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    middleware = RateLimitMiddleware(app, jwt_secret="s", redis_client=redis)
    status, _, _ = await _send_request(middleware, _scope())
    assert status == 200


async def test_429_mediante_composicion_fastapi_conserva_cabecera_cors():
    redis = _FakeRedis()
    app = FastAPI()
    app.add_middleware(
        RateLimitMiddleware, jwt_secret="s", redis_client=redis
    )
    # CORS es la capa más externa, igual que en main.py.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.post("/api/v1/auth/login")
    async def login() -> dict[str, bool]:
        return {"ok": True}

    headers = {"Origin": "http://localhost:5173"}
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        for _ in range(30):
            response = await client.post("/api/v1/auth/login", headers=headers)
            assert response.status_code == 200
        limited = await client.post("/api/v1/auth/login", headers=headers)

    assert limited.status_code == 429
    assert limited.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert limited.headers.get("retry-after") is not None
