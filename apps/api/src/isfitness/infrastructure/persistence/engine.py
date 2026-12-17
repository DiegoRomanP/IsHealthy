"""Engine SQLAlchemy async con pool tuneado (Etapa 6: rendimiento).

`get_engine`/`get_session_factory` sustituyen a las factorías locales de
presentation/dependencies.py: con ~1000 usuarios concurrentes el pool por
defecto (5 + overflow 10) se agota y las peticiones esperan una conexión
libre, lo que dispara el p95. Configuración elegida:

- pool_size=20 + max_overflow=10 → hasta 30 conexiones por worker uvicorn
  (60 con 2 workers; por debajo del max_connections=100 de PostgreSQL).
- pool_pre_ping=True → descarta conexiones caídas antes de usarlas.
- pool_recycle=1800 → evita conexiones caducadas por timeouts del servidor.
"""
from __future__ import annotations

from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from isfitness.infrastructure.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    return create_async_engine(
        get_settings().database_url,
        pool_size=20,
        max_overflow=10,
        pool_pre_ping=True,
        pool_recycle=1800,
    )


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)
