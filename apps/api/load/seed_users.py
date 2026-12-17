"""Seed de datos para la prueba de carga (Etapa 6).

Crea N usuarios de prueba directamente en PostgreSQL (default 50) y
guarda sus tokens JWT en `tokens.json` para que locust los reutilice.

Los tokens se emiten localmente con el mismo JWT_SECRET de la API en vez
de pasar por POST /auth/login: el rate limit de auth (30/hora por IP,
anadido en esta misma etapa) bloquearia un login masivo desde una sola
maquina, y un JWT HS256 firmado con el mismo secreto es exactamente lo
que devolveria /auth/login. No se toca ningun endpoint: solo INSERT.

Ademas genera contenido inicial para que las tareas tengan datos reales
que medir: --posts publicaciones, --comments comentarios y --products
productos basicos. Los usuarios son idempotentes por email (upsert);
posts/comentarios/productos se insertan solo si no existian antes.

Uso:
    python load/seed_users.py                       # 50 usuarios
    python load/seed_users.py --count 500 --posts 500 --comments 1000
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import create_async_engine

from isfitness.domain.ids import new_id
from isfitness.infrastructure.auth.hasher import PasslibPasswordHasher
from isfitness.infrastructure.auth.token import JoseTokenService
from isfitness.infrastructure.config import get_settings
from isfitness.infrastructure.persistence.models import (
    CommentORM,
    PostORM,
    ProductORM,
    UserORM,
)

_TOKENS_FILE = Path(__file__).resolve().parent / "tokens.json"
_PASSWORD = "LoadTest#2026"

_POST_CONTENTS = (
    "Nuevo hallazgo en el super: que tal el perfil nutricional?",
    "Semana 3 sin azucar anadido, animo equipo!",
    "Duda con esta barrita para el post-entreno",
    "Mi desayuno de hoy, alto en fibra",
    "Alguien ha probado esta marca de yogur?",
    "Cambio de harina integral, gran decision",
    "Lentejas de siempre, etiqueta limpia",
    "Cuidado con el sodio de este snack",
)

_COMMENT_CONTENTS = (
    "Buen ojo con la etiqueta!",
    "Yo lo tomo despues de entrenar y me va bien",
    "Cuanto azucar anadido tiene?",
    "Gracias por el analisis",
    "El score me parece justo",
    "Tómalo con moderación",
)

_PRODUCT_NAMES = (
    ("Yogur natural entero", "Lacteos Los Prados"),
    ("Barrita de avena y miel", "NutriBar"),
    ("Galletas marias integrales", "Dolce Vita"),
    ("Bebida de avena sin azucar", "Verde Vida"),
    ("Pan de molde integral", "Panaderia Sol"),
    ("Crema de cacahuete 100%", "NaturalFit"),
    ("Te verde matcha", "TeaHouse"),
    ("Salmorejo listo para servir", "Legumbres del Sur"),
    ("Copa de helado de yogur", "Frio intenso"),
    ("Bolitas de queso curado", "Queseria Real"),
)


async def seed(count: int, posts: int, comments: int, products: int) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    hasher = PasslibPasswordHasher()
    tokens = JoseTokenService(
        secret=settings.jwt_secret, expire_days=settings.access_token_expire_days
    )
    rng = random.Random(42)
    now = datetime.now(timezone.utc)
    # Todos comparten contrasena -> un solo hash bcrypt (el hash de la misma
    # contrasena es interchangeable; hashear 500 veces tardaba >2 min).
    password_hash = hasher.hash(_PASSWORD)

    async with engine.begin() as conn:
        # --- Usuarios (upsert por email; username derivado del email) ---
        user_rows: list[dict] = [
            {
                "id": new_id(),
                "email": f"loadtest{i:04d}@example.com",
                "username": f"loadtest{i:04d}",
                "password_hash": password_hash,
                "created_at": now - timedelta(days=rng.randint(1, 30)),
            }
            for i in range(count)
        ]
        await conn.execute(
            pg_insert(UserORM)
            .values(user_rows)
            .on_conflict_do_nothing(index_elements=["email"])
        )
        seeded_emails = [row["email"] for row in user_rows]
        id_by_email = dict(
            (await conn.execute(
                select(UserORM.email, UserORM.id).where(
                    UserORM.email.in_(seeded_emails)
                )
            ))
            .all()
        )
        print(f"usuarios loadtest en BD: {len(id_by_email)}")

        # --- Posts (solo la primera vez que hay 0 posts loadtest) ---
        total_posts = int(
            await conn.scalar(select(func.count()).select_from(PostORM)) or 0
        )
        inserted_posts = 0
        if total_posts == 0 and posts > 0:
            author_ids = list(id_by_email.values())
            post_rows = [
                {
                    "id": new_id(),
                    "user_id": rng.choice(author_ids),
                    "content": rng.choice(_POST_CONTENTS),
                    "image_id": None,
                    "product_id": None,
                    "created_at": now
                    - timedelta(seconds=rng.randint(60, 60 * 60 * 24 * 30)),
                }
                for _ in range(posts)
            ]
            await conn.execute(pg_insert(PostORM).values(post_rows))
            inserted_posts = len(post_rows)
        all_posts = (
            (await conn.execute(select(PostORM.id).order_by(PostORM.created_at)))
            .scalars()
            .all()
        )
        print(f"posts insertados ahora: {inserted_posts}; posts en BD: {len(all_posts)}")

        # --- Productos basicos (hasta alcanzar --products sin fingerprint) ---
        fingerprintless = int(
            await conn.scalar(
                select(func.count())
                .select_from(ProductORM)
                .where(ProductORM.fingerprint.is_(None))
            )
            or 0
        )
        inserted_products = 0
        product_rows: list[dict] = []
        for i in range(fingerprintless, products):
            name, brand = _PRODUCT_NAMES[i % len(_PRODUCT_NAMES)]
            variant = i // len(_PRODUCT_NAMES)
            label = f"{name} {variant}" if variant else name
            product_rows.append(
                {
                    "id": new_id(),
                    "name": label,
                    "brand": brand,
                    "fingerprint": None,  # evita colision con fingerprints reales
                    "created_at": now - timedelta(days=rng.randint(0, 90)),
                    "analysis_count": rng.randint(1, 40),
                }
            )
        if product_rows:
            await conn.execute(pg_insert(ProductORM).values(product_rows))
            inserted_products = len(product_rows)
        print(
            f"productos insertados ahora: {inserted_products}; "
            f"productos sin fingerprint en BD: {fingerprintless + inserted_products}"
        )

        # --- Comentarios (solo la primera vez) ---
        total_comments = int(
            await conn.scalar(select(func.count()).select_from(CommentORM)) or 0
        )
        inserted_comments = 0
        if total_comments == 0 and comments > 0 and all_posts:
            author_ids = list(id_by_email.values())
            comment_rows = [
                {
                    "id": new_id(),
                    "post_id": rng.choice(all_posts),
                    "user_id": rng.choice(author_ids),
                    "content": rng.choice(_COMMENT_CONTENTS),
                    "created_at": now - timedelta(seconds=rng.randint(0, 86400)),
                }
                for _ in range(comments)
            ]
            await conn.execute(pg_insert(CommentORM).values(comment_rows))
            inserted_comments = len(comment_rows)
        print(f"comentarios insertados ahora: {inserted_comments}")

    await engine.dispose()

    # --- Tokens: uno por usuario loadtest*, con el id REAL de la BD
    # (en re-ejecuciones el usuario ya existe y conserva su id original).
    payload = {
        "users": [
            {
                "email": row["email"],
                "username": row["username"],
                "token": tokens.create_access_token(id_by_email[row["email"]]),
            }
            for row in user_rows
        ]
    }
    _TOKENS_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"tokens escritos: {_TOKENS_FILE} ({len(payload['users'])} usuarios)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=50, help="usuarios a crear")
    parser.add_argument("--posts", type=int, default=300, help="posts a crear")
    parser.add_argument("--comments", type=int, default=600, help="comentarios a crear")
    parser.add_argument(
        "--products", type=int, default=120, help="productos basicos a crear"
    )
    args = parser.parse_args()
    asyncio.run(seed(args.count, args.posts, args.comments, args.products))


if __name__ == "__main__":
    main()
