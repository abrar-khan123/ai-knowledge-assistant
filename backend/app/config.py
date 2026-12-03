"""Typed application settings loaded from environment variables / .env.

The local edition binds to 127.0.0.1 and never needs the internet after setup.
The demo edition (DEMO_MODE=true) binds publicly, serves the built frontend,
seeds sample data on boot and enables per-IP rate limits.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent


def _repo_path(env_key: str, default: str) -> str:
    """Resolve a path relative to the backend dir unless already absolute."""
    raw = os.environ.get(env_key, default)
    p = Path(raw)
    return str(p if p.is_absolute() else (BACKEND_DIR / p).resolve())


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- application -------------------------------------------------------
    app_name: str = "Enterprise AI Knowledge Assistant"
    app_version: str = "2.0.0"
    demo_mode: bool = False
    log_level: str = "INFO"
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    trust_proxy_headers: bool = False
    serve_frontend: bool = True
    frontend_dist_dir: str = str(REPO_DIR / "frontend" / "dist")

    # --- storage ------------------------------------------------------------
    data_dir: str = _repo_path("DATA_DIR", "./data")
    models_dir: str = _repo_path("MODELS_DIR", "./data/models")

    # --- LLM -----------------------------------------------------------------
    llm_backend: str = "mock"  # ollama | llamacpp | mock
    ollama_host: str = "http://127.0.0.1:11434"
    llm_model: str = "llama3.2:3b"
    gguf_repo: str = "Qwen/Qwen2.5-0.5B-Instruct-GGUF"
    gguf_file: str = "qwen2.5-0.5b-instruct-q4_k_m.gguf"
    gguf_path: str = _repo_path(
        "GGUF_PATH", "./data/models/gguf/qwen2.5-0.5b-instruct-q4_k_m.gguf"
    )
    llm_first_token_timeout: int = 30

    # --- embeddings ----------------------------------------------------------
    embedding_backend: str = "auto"  # auto | sentence_transformers | deterministic
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = 384

    # --- RAG -------------------------------------------------------------------
    chunk_target_tokens: int = 650
    chunk_overlap_tokens: int = 100
    top_k: int = 5
    min_score: float = 0.3
    context_budget_tokens: int = 3000
    memory_turns: int = 6

    # --- auth ------------------------------------------------------------------
    jwt_secret: str = "change-me-generate-a-long-random-string"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    # --- uploads -----------------------------------------------------------------
    max_upload_mb: int = 25

    # --- rate limits ---------------------------------------------------------------
    auth_rate_per_min: int = 5
    demo_chat_per_hour: int = 10
    demo_max_message_chars: int = 500

    # --- demo edition ----------------------------------------------------------
    demo_user_email: str = "demo@example.com"
    demo_user_password: str = "demo1234"
    sample_docs_dir: str = str(REPO_DIR / "sample_docs")
    seed_on_boot: bool = True
    reset_hour_utc: int = 3

    # --- mock provider --------------------------------------------------------
    mock_llm_delay: float = 0.01

    # --- derived paths ----------------------------------------------------------
    @property
    def db_path(self) -> Path:
        return Path(self.data_dir) / "app.db"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path}"

    @property
    def chroma_dir(self) -> Path:
        return Path(self.data_dir) / "chroma"

    @property
    def upload_dir(self) -> Path:
        return Path(self.data_dir) / "uploads"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def bind_host(self) -> str:
        """Demo edition must accept connections from outside the container."""
        return "0.0.0.0" if self.demo_mode else self.host


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    Path(s.data_dir).mkdir(parents=True, exist_ok=True)
    Path(s.models_dir).mkdir(parents=True, exist_ok=True)
    Path(s.chroma_dir).mkdir(parents=True, exist_ok=True)
    Path(s.upload_dir).mkdir(parents=True, exist_ok=True)
    # Keep HF cache inside ./data so the local edition stays self-contained.
    os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", s.models_dir)
    os.environ.setdefault("HF_HOME", str(Path(s.models_dir) / "hf"))
    return s


settings = get_settings()
