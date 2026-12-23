"""Environment-backed configuration via pydantic-settings (zero hardcoded model IDs)."""

from __future__ import annotations

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # gRPC Server
    grpc_host: str = "127.0.0.1"
    grpc_port: int = 50051
    grpc_auth_token: str = ""

    # Redis & Worker
    redis_url: str = "redis://127.0.0.1:6379/0"
    redis_fallback_memory: bool = True
    embed_worker: bool = True
    sim_step_delay: float = 0.5

    # Storage & Logging
    sqlite_path: str = "data/mission_control.db"
    log_level: str = "INFO"

    # Google Gemini (official google-genai SDK) - loaded exclusively from .env
    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_stt_model: str = ""

    # xAI Grok (OpenAI-compatible API) - loaded exclusively from .env
    xai_api_key: str = ""
    xai_base_url: str = "https://api.x.ai/v1"
    xai_model: str = ""

    # AI Router role mapping
    ai_route_architecture_provider: str = "gemini"
    ai_route_social_provider: str = "grok"
    ai_route_default_provider: str = "gemini"

    # PC Control & Local Media (ComfyUI)
    comfyui_url: str = "http://127.0.0.1:8188"
    comfyui_dir: str = r"C:\AI_Studio\ComfyUI"
    allowed_roots: str = ""
    auto_pilot: bool = False
    auto_approve_commands: bool = False

    # Social Media Official APIs
    public_base_url: str = ""
    ig_user_id: str = ""
    ig_access_token: str = ""
    ig_graph_version: str = "v22.0"

    tiktok_access_token: str = ""

    fanvue_client_id: str = ""
    fanvue_client_secret: str = ""
    fanvue_access_token: str = ""
    fanvue_refresh_token: str = ""
    fanvue_api_version: str = "2025-06-26"

    reply_persona: str = "Răspunde prietenos, natural și captivant, concis și autentic."


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings loaded from environment and .env."""
    return Settings()
