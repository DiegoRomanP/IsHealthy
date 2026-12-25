from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class WorkerSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    redis_url: str = "redis://localhost:6379/0"
    database_url: str = "postgresql+psycopg://isfitness:isfitness@localhost:5432/isfitness"
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "isfitness-media"
    ocr_provider_chain: tuple[str, ...] = ("ocr_fast", "ocr_vlm")
    detector_model_path: str = ""
    siglip2_model_path: str = ""
    vlm_endpoint: str = ""
    vlm_model: str = "paddleocr-vl"
    vlm_api_key: str = ""
    off_base_url: str = "https://world.openfoodfacts.org"
    off_timeout_seconds: float = 3.0
    visual_high_threshold: float = 0.88
    visual_candidate_threshold: float = 0.76
    ocr_confidence_threshold: float = 0.75
    stream_name: str = "isfitness:analysis:jobs"
    consumer_group: str = "ocr-workers"
