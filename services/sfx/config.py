"""Configuration for the Stable Audio 3 sidecar."""

from __future__ import annotations

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

MODEL_ALIASES = {
    "stabilityai/stable-audio-3-small-sfx": "small-sfx",
    "stabilityai/stable-audio-3-small-sfx-base": "small-sfx-base",
    "stabilityai/stable-audio-3-medium": "medium",
    "stabilityai/stable-audio-3-medium-base": "medium-base",
    "stabilityai/stable-audio-3-small-music": "small-music",
    "stabilityai/stable-audio-3-small-music-base": "small-music-base",
}


class SFXServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=None,
        extra="ignore",
        case_sensitive=False,
    )

    sa3_model: str = "small-sfx"
    sa3_device: str = "cpu"
    sa3_backend: Literal["torch", "fake"] = "torch"
    sa3_max_concurrency: int = 1
    sa3_threads: int = 4
    sa3_model_cache: str = ""
    sa3_max_duration_s: float = 120.0
    sa3_default_steps: int = 8
    sa3_default_cfg_scale: float = 1.0

    sfx_api_token: str = ""
    hf_token: str = ""

    @property
    def resolved_model(self) -> str:
        return MODEL_ALIASES.get(self.sa3_model, self.sa3_model)


def get_settings() -> SFXServiceSettings:
    return SFXServiceSettings()
