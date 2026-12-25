"""Escenarios de carga IsFitNess (Etapa 6).

Tareas ponderadas:
- 60% browse feed: 2-4 paginaciones siguiendo next_cursor.
- 20% ver post + comentarios del post.
- 10% analisis de imagen (POST /api/v1/analysis, multipart, imagen PNG
  pequena generada al vuelo; sin GEMINI_API_KEY -> FakeGeminiExtractor).
- 10% busqueda de productos.

Los tokens vienen de load/tokens.json (creados por seed_users.py) y se
reparten round-robin entre los usuarios virtuales: no se hace login
durante la prueba porque el rate limit de auth (30/h/IP) bloquearia el
login masivo desde una sola maquina.

El 429 del endpoint /analysis (10/h/usuario) es comportamiento esperado
del contrato: se marca como exito en las metricas de locust y se cuenta
aparte para el reporte.

Uso headless (rampa 0->500 en 2 min + 3 min sostenido):
    locust -f load/locustfile.py --headless -u 500 -r 4.2 \
        --run-time 5m --host http://localhost:8000 \
        --csv load/results/etapa6_500
"""
from __future__ import annotations

import itertools
import json
import random
import struct
import zlib
from pathlib import Path

from locust import HttpUser, between, events, task

_LOAD_DIR = Path(__file__).resolve().parent
_TOKENS_FILE = _LOAD_DIR / "tokens.json"

# Reparto round-robin de tokens entre usuarios virtuales.
_token_cycle = itertools.cycle([])
_analysis_429s = itertools.count()


def _png_bytes(size: int = 64) -> bytes:
    """PNG solido minimo, generado sin dependencias (~200 B)."""
    raw = b"".join(b"\x00" + bytes([200, 120, 60]) * size for _ in range(size))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


TEST_IMAGE = _png_bytes()
SAMPLE_BARCODES = (
    "7501000000001",
    "7501000000002",
    "7501000000003",
    "7790000000001",
)


@events.test_start.add_listener
def _load_tokens(environment, **kwargs) -> None:
    global _token_cycle
    if not _TOKENS_FILE.is_file():
        raise SystemExit(
            f"Falta {_TOKENS_FILE}: ejecuta primero load/seed_users.py"
        )
    users = json.loads(_TOKENS_FILE.read_text(encoding="utf-8"))["users"]
    _token_cycle = itertools.cycle(u["token"] for u in users)
    print(f"[locust] {len(users)} tokens cargados de {_TOKENS_FILE}")


class IsFitnessUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self) -> None:
        self.token = next(_token_cycle)

    @property
    def auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def _feed_page(self, cursor: str | None) -> tuple[list[dict], str | None] | None:
        """GET /api/v1/feed; devuelve (posts, next_cursor) de la pagina."""
        params: dict[str, str | int] = {"limit": 20}
        if cursor:
            params["cursor"] = cursor
        with self.client.get(
            "/api/v1/feed",
            params=params,
            headers=self.auth_headers,
            catch_response=True,
            name="/api/v1/feed",
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"feed -> {resp.status_code}")
                return None
            body = resp.json()
            return body.get("posts", []), body.get("next_cursor")

    @task(60)
    def browse_feed(self) -> None:
        """Feed: primera pagina + 1-3 paginaciones siguiendo next_cursor."""
        pages = random.randint(2, 4)
        cursor: str | None = None
        for _ in range(pages):
            result = self._feed_page(cursor)
            if result is None:
                return
            posts, cursor = result
            if not cursor:
                return

    @task(20)
    def view_post_and_comments(self) -> None:
        result = self._feed_page(None)
        if result is None:
            return
        posts, _ = result
        if not posts:
            return
        post = random.choice(posts)
        post_id = post.get("id")
        if not post_id:
            return
        with self.client.get(
            f"/api/v1/posts/{post_id}",
            headers=self.auth_headers,
            catch_response=True,
            name="/api/v1/posts/[id]",
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"post -> {resp.status_code}")
                return
        with self.client.get(
            f"/api/v1/posts/{post_id}/comments",
            headers=self.auth_headers,
            catch_response=True,
            name="/api/v1/posts/[id]/comments",
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"comments -> {resp.status_code}")

    @task(10)
    def analyze_image(self) -> None:
        with self.client.post(
            "/api/v1/analysis",
            headers=self.auth_headers,
            files={"image": ("test.png", TEST_IMAGE, "image/png")},
            catch_response=True,
            name="/api/v1/analysis",
        ) as resp:
            if resp.status_code == 429:
                # Esperado: contrato 10 analisis/hora por usuario.
                next(_analysis_429s)
                resp.success()
            elif resp.status_code not in (200, 202):
                resp.failure(f"analysis -> {resp.status_code}")

    @task(10)
    def search_products(self) -> None:
        query = random.choice(
            ["yogur", "barrita", "integral", "avena", "queso", ""]
        )
        with self.client.get(
            "/api/v1/products",
            params={"q": query, "limit": 20},
            headers=self.auth_headers,
            catch_response=True,
            name="/api/v1/products?q",
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"search -> {resp.status_code}")

    @task(15)
    def browse_misleading_claims_feed(self) -> None:
        with self.client.get(
            "/api/v1/feed",
            params={"post_type": "misleading_claim", "limit": 20},
            headers=self.auth_headers,
            catch_response=True,
            name="/api/v1/feed?post_type=misleading_claim",
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"feed misleading_claim -> {resp.status_code}")

    @task(10)
    def view_product_alternatives(self) -> None:
        with self.client.get(
            "/api/v1/products",
            params={"limit": 20},
            headers=self.auth_headers,
            catch_response=True,
            name="/api/v1/products?q",
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"products list -> {resp.status_code}")
                return
            products = resp.json().get("products", [])
        if not products:
            return
        product_id = random.choice(products).get("id")
        if not product_id:
            return
        with self.client.get(
            f"/api/v1/products/{product_id}/alternatives",
            params={"limit": 10},
            headers=self.auth_headers,
            catch_response=True,
            name="/api/v1/products/[id]/alternatives",
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"alternatives -> {resp.status_code}")

    @task(10)
    def analyze_barcode_fast_path(self) -> None:
        barcode = random.choice(SAMPLE_BARCODES)
        with self.client.post(
            "/api/v1/analysis",
            headers=self.auth_headers,
            files={"image": ("test.png", TEST_IMAGE, "image/png")},
            data={"barcode": barcode},
            catch_response=True,
            name="/api/v1/analysis (barcode)",
        ) as resp:
            if resp.status_code == 429:
                next(_analysis_429s)
                resp.success()
            elif resp.status_code not in (200, 202):
                resp.failure(f"analysis barcode -> {resp.status_code}")


@events.test_stop.add_listener
def _report_429s(environment, **kwargs) -> None:
    print("[locust] respuestas 429 (esperadas) en /analysis:", next(_analysis_429s))
