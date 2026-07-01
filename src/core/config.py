"""应用配置 — 环境变量 + config.yaml"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent.parent


def _load_yaml_config() -> dict[str, Any]:
    path = ROOT_DIR / "config.yaml"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


_yaml = _load_yaml_config()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default=_yaml.get("app", {}).get("name", "Design Asset Studio"))
    app_env: str = Field(default=_yaml.get("app", {}).get("env", "development"), alias="APP_ENV")
    app_debug: bool = Field(default=_yaml.get("app", {}).get("debug", True))
    app_secret_key: str = Field(default="change-me", alias="APP_SECRET_KEY")

    server_host: str = Field(default=_yaml.get("server", {}).get("host", "0.0.0.0"), alias="API_HOST")
    server_port: int = Field(default=_yaml.get("server", {}).get("port", 8780), alias="API_PORT")
    cors_origins: list[str] = Field(
        default_factory=lambda: _yaml.get("server", {}).get("cors_origins", ["*"])
    )

    database_url: str = Field(
        default="sqlite+aiosqlite:///./data/studio.db",
        alias="DATABASE_URL",
    )

    assets_library_root: Path = Field(
        default=Path(_yaml.get("assets_library", {}).get("root", "./assets_library")),
        alias="ASSETS_LIBRARY_ROOT",
    )

    qdrant_url: str = Field(
        default=_yaml.get("qdrant", {}).get("url", "http://localhost:6333"),
        alias="QDRANT_URL",
    )
    qdrant_collection: str = Field(
        default=_yaml.get("qdrant", {}).get("collection", "design_assets"),
        alias="QDRANT_COLLECTION",
    )
    qdrant_vector_size: int = Field(
        default=_yaml.get("qdrant", {}).get("vector_size", 512),
    )

    min_score: float = Field(default=_yaml.get("retrieval", {}).get("min_score", 0.72))
    retrieval_top_k: int = Field(default=_yaml.get("retrieval", {}).get("top_k", 5))
    default_license_filter: str = Field(
        default=_yaml.get("retrieval", {}).get("default_license_filter", "commercial")
    )

    design_output_dir: Path = Field(
        default=Path(_yaml.get("design", {}).get("output_dir", "./outputs"))
    )
    design_default_size: str = Field(
        default=_yaml.get("design", {}).get("default_size", "1080x1920")
    )
    enable_generation_fallback: bool = Field(
        default=_yaml.get("design", {}).get("enable_generation_fallback", True)
    )
    generation_api_url: str = Field(
        default=_yaml.get("generation", {}).get("api_url", ""),
        alias="GENERATION_API_URL",
    )
    generation_api_key: str = Field(
        default=_yaml.get("generation", {}).get("api_key", ""),
        alias="GENERATION_API_KEY",
    )
    image_generation_model: str = Field(
        default=_yaml.get("generation", {}).get("model", "wanx-v1"),
        alias="IMAGE_GENERATION_MODEL",
    )

    llm_api_key: str = Field(default="", alias="LLM_API_KEY")
    llm_base_url: str = Field(default="", alias="LLM_BASE_URL")

    embedding_backend: str = Field(
        default=_yaml.get("embedding", {}).get("backend", "auto"),
        alias="EMBEDDING_BACKEND",
    )
    embedding_text_model: str = Field(
        default=_yaml.get("embedding", {}).get("text_model", "text-embedding-v3"),
        alias="EMBEDDING_TEXT_MODEL",
    )
    embedding_vision_model: str = Field(
        default=_yaml.get("embedding", {}).get("vision_model", "qwen3-vl-embedding"),
        alias="EMBEDDING_VISION_MODEL",
    )
    embedding_dimensions: int = Field(
        default=_yaml.get("embedding", {}).get("dimensions", 512),
        alias="EMBEDDING_DIMENSIONS",
    )
    embedding_clip_model: str = Field(
        default=_yaml.get("embedding", {}).get("clip_model", "ViT-B-32/openai"),
    )

    poster_parse_mode: str = Field(
        default=_yaml.get("poster", {}).get("parse_mode", "rule"),
        alias="POSTER_PARSE_MODE",
    )
    poster_chat_model: str = Field(
        default=_yaml.get("poster", {}).get("chat_model", "qwen-plus"),
        alias="POSTER_CHAT_MODEL",
    )

    @property
    def effective_api_key(self) -> str:
        return self.llm_api_key or self.generation_api_key

    redis_url: str = Field(
        default=_yaml.get("queue", {}).get("redis_url", "redis://localhost:6379/0"),
        alias="REDIS_URL",
    )
    queue_backend: str = Field(default=_yaml.get("queue", {}).get("backend", "memory"))

    storage_backend: str = Field(default=_yaml.get("storage", {}).get("backend", "local"))
    minio_endpoint: str = Field(default="localhost:9000", alias="MINIO_ENDPOINT")
    minio_access_key: str = Field(default="minioadmin", alias="MINIO_ACCESS_KEY")
    minio_secret_key: str = Field(default="minioadmin", alias="MINIO_SECRET_KEY")
    minio_bucket: str = Field(
        default=_yaml.get("storage", {}).get("minio_bucket", "design-studio"),
        alias="MINIO_BUCKET",
    )
    minio_secure: bool = Field(default=False, alias="MINIO_SECURE")

    api_key_header: str = Field(
        default=_yaml.get("auth", {}).get("api_key_header", "X-API-Key")
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
