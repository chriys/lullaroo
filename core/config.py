"""Central configuration.

Everything tunable lives here and can be overridden with environment
variables or a `.env` file at the project root.  The defaults are chosen for
cheap daily production: DeepSeek for text, OpenAI ``tts-1`` for narration and
Flux.1 Schnell for stills.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ------------------------------------------------------------------ app
    app_name: str = "Lullaroo"
    app_version: str = "0.1.0"
    environment: Literal["dev", "prod"] = "dev"
    data_dir: Path = ROOT / "data" / "runtime"

    # ------------------------------------------------------------------ LLM
    # `deepseek` is the default.  Point `llm_provider` at `openai` or `custom`
    # to swap models without touching any agent code.
    llm_provider: Literal["deepseek", "openai", "custom"] = "deepseek"
    llm_model: str | None = None
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_temperature: float = 0.75
    llm_timeout_seconds: float = 180.0

    deepseek_api_key: str | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"

    # ------------------------------------------------------------------ TTS
    tts_model: str = "tts-1"
    tts_default_voice: str = "onyx"
    tts_speed: float = 1.0
    tts_max_chars: int = 3500

    # --------------------------------------------------------------- images
    fal_key: str | None = None
    image_model: str = "fal-ai/flux/schnell"
    image_size: str = "landscape_16_9"
    image_steps: int = 4
    max_scenes: int = 5

    # -------------------------------------------------------------- pipeline
    outline_candidates: int = 2
    max_outline_iterations: int = 3
    outline_score_threshold: float = 8.0
    max_script_iterations: int = 3
    script_score_threshold: float = 8.0
    word_target_ratio: float = 150.0  # words per audio minute

    # ----------------------------------------------------------------- media
    video_fps: int = 30
    video_width: int = 1280
    video_height: int = 720
    ken_burns_zoom: float = 1.12
    xfade_seconds: float = 0.6
    title_font_path: str | None = None

    # ------------------------------------------------------------------- api
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    max_concurrent_runs: int = 2
    demo_mode: Literal["auto", "on", "off"] = "auto"

    # --------------------------------------------------------------- helpers
    @property
    def resolved_data_dir(self) -> Path:
        path = self.data_dir
        if not path.is_absolute():
            path = ROOT / path
        return path

    @property
    def episodes_dir(self) -> Path:
        return self.resolved_data_dir / "episodes"

    @property
    def bibles_dir(self) -> Path:
        return self.resolved_data_dir / "bibles"

    @property
    def db_path(self) -> Path:
        return self.resolved_data_dir / "lullaroo.db"

    @property
    def checkpoint_path(self) -> Path:
        return self.resolved_data_dir / "checkpoints.sqlite"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    def ensure_dirs(self) -> None:
        for path in (self.resolved_data_dir, self.episodes_dir, self.bibles_dir):
            path.mkdir(parents=True, exist_ok=True)

    # ----------------------------------------------------------- LLM config
    @property
    def llm_key(self) -> str:
        if self.llm_provider == "deepseek":
            return self.llm_api_key or self.deepseek_api_key or ""
        if self.llm_provider == "openai":
            return self.llm_api_key or self.openai_api_key or ""
        return self.llm_api_key or ""

    @property
    def llm_endpoint(self) -> str:
        if self.llm_base_url:
            return self.llm_base_url
        if self.llm_provider == "deepseek":
            return self.deepseek_base_url
        if self.llm_provider == "openai":
            return "https://api.openai.com/v1"
        return ""

    @property
    def llm_name(self) -> str:
        if self.llm_model:
            return self.llm_model
        if self.llm_provider == "deepseek":
            return self.deepseek_model
        if self.llm_provider == "openai":
            return self.openai_model
        return "custom"

    @property
    def is_demo(self) -> bool:
        if self.demo_mode == "on":
            return True
        if self.demo_mode == "off":
            return False
        return not bool(self.llm_key)

    @property
    def tts_available(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def images_available(self) -> bool:
        return bool(self.fal_key or os.getenv("FAL_KEY"))

    @property
    def fal_key_resolved(self) -> str:
        return self.fal_key or os.getenv("FAL_KEY") or ""

    def feature_flags(self) -> dict[str, bool | str]:
        return {
            "llm": not self.is_demo,
            "tts": self.tts_available,
            "images": self.images_available,
            "demo": self.is_demo,
            "model": self.llm_name,
            "provider": self.llm_provider,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
