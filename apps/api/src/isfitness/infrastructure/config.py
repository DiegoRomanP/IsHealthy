"""Settings (pydantic-settings) + wiring de adaptadores.

Lee `.env` de la raíz del monorepo si existe (y `apps/api/.env` como
fallback); los defaults coinciden con `.env.example`, así que el entorno
funciona sin configuración extra.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_PACKAGE_DIR = Path(__file__).resolve()
_REPO_ENV_FILE = _PACKAGE_DIR.parents[5] / ".env"  # IsFitNess/.env
_API_ENV_FILE = _PACKAGE_DIR.parents[3] / ".env"  # apps/api/.env

_ENV_FILE: tuple[str, ...] = tuple(
    str(p) for p in (_REPO_ENV_FILE, _API_ENV_FILE) if p.is_file()
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE if _ENV_FILE else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = (
        "postgresql+psycopg://isfitness:isfitness@localhost:5432/isfitness"
    )
    redis_url: str = "redis://localhost:6379/0"
    environment: str = "dev"  # dev | prod (ENVIRONMENT)
    jwt_secret: str = "change-me"
    access_token_expire_days: int = 7
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8081"]
    # Solo activar detrás de un proxy inverso confiable que fije/limpie
    # X-Forwarded-For; si es False se usa la IP del socket peer.
    trust_x_forwarded_for: bool = False

    # Gemini Vision (vacío → FakeGeminiExtractor determinista, sin red).
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    ocr_mode: str = "free"
    ocr_vlm_endpoint: str = ""
    ocr_vlm_model: str = "paddleocr-vl"
    off_enabled: bool = True
    visual_high_threshold: float = 0.88
    visual_candidate_threshold: float = 0.76

    # S3/MinIO para imágenes originales (defaults del .env.example).
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "isfitness-media"

    db_backend: str = "postgres"
    dynamodb_table: str = "isfitness"
    dynamodb_endpoint: str = ""
    aws_region: str = "us-east-1"
    cloudfront_domain: str = ""
    sqs_queue_url: str = ""
    analysis_cloud_timeout_s: float = 6.0


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.jwt_secret == "change-me" and settings.environment != "dev":
        raise RuntimeError(
            "JWT_SECRET no puede ser 'change-me' fuera de dev: define "
            "JWT_SECRET (y ENVIRONMENT) en el .env antes de arrancar."
        )
    return settings
