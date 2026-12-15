"""Application settings. All configuration comes from environment variables (see .env.example)."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"
    log_json: bool = False
    cors_origins: str = "http://localhost:5173"

    # --- infrastructure
    database_url: str = "postgresql+psycopg://postgres@localhost:5433/scholarflow"
    redis_url: str | None = None
    task_mode: Literal["inline", "celery"] = "inline"

    # --- auth
    auth_mode: Literal["local", "supabase"] = "local"
    jwt_secret: str = "dev-only-change-me-dev-only-change-me"  # local mode signing key; MUST be overridden in prod
    jwt_ttl_minutes: int = 60 * 24
    supabase_url: str | None = None
    supabase_jwt_secret: str | None = None  # HS256 projects; if unset, JWKS (asymmetric keys) is used
    supabase_service_key: str | None = None  # server-side only, used for Storage
    supabase_bucket: str = "documents"
    allow_registration: bool = True

    # --- storage
    storage_backend: Literal["local", "supabase"] = "local"
    storage_dir: str = "./.data/uploads"

    # --- uploads
    max_upload_mb: int = 25
    max_pdf_pages: int = 600

    # --- providers
    llm_provider: Literal["heuristic", "openai", "anthropic"] = "heuristic"
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str | None = None
    llm_timeout_s: float = 60.0
    embedding_provider: Literal["hashing", "openai"] = "hashing"
    embedding_model: str = "text-embedding-3-small"
    embedding_base_url: str | None = None  # defaults to llm_base_url
    embedding_api_key: str | None = None  # defaults to llm_api_key
    embedding_dim: int = 384  # pgvector column width; changing it requires a new migration/re-embed

    # --- RAG
    rag_top_k: int = 6
    rag_candidates: int = 30
    rag_min_cosine: float = 0.2  # abstain unless some lexical match or cosine >= this
    chunk_target_tokens: int = 220
    chunk_max_tokens: int = 320
    chunk_overlap_tokens: int = 40

    # --- limits
    rate_limit_default_per_min: int = 120
    rate_limit_ai_per_min: int = 20
    rate_limit_upload_per_min: int = 10

    # --- demo
    demo_mode: bool = False

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def validate_for_prod(self) -> list[str]:
        problems: list[str] = []
        if self.env == "prod":
            if self.jwt_secret.startswith("dev-only"):
                problems.append("JWT_SECRET must be overridden in production")
            if self.auth_mode == "local":
                problems.append("AUTH_MODE=local is intended for development/demo only")
            if "*" in self.cors_list:
                problems.append("CORS_ORIGINS must not contain '*'")
        if self.auth_mode == "supabase" and not (self.supabase_url or self.supabase_jwt_secret):
            problems.append("AUTH_MODE=supabase requires SUPABASE_URL (JWKS) or SUPABASE_JWT_SECRET")
        if self.storage_backend == "supabase" and not (self.supabase_url and self.supabase_service_key):
            problems.append("STORAGE_BACKEND=supabase requires SUPABASE_URL and SUPABASE_SERVICE_KEY")
        if self.llm_provider != "heuristic" and not self.llm_api_key:
            problems.append(f"LLM_PROVIDER={self.llm_provider} requires LLM_API_KEY")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()


