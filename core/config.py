"""Central configuration.

Everything tunable lives here and can be overridden with environment
variables or a `.env` file at the project root.  The defaults are chosen for
cheap daily production: DeepSeek for text, ElevenLabs for cinematic narration
(Google Cloud Chirp 3 HD is the second provider) and Flux.1 Schnell for stills.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import SecretStr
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

    # --------------------------------------------------------------- accounts
    # Off only for local experiments and tests: everyone is a local admin.
    auth_enabled: bool = True
    # Created at startup when the studio has no admin yet (never overwritten:
    # after that, change the password in Settings).
    admin_email: str = ""
    admin_password: SecretStr = SecretStr("")
    admin_name: str = "Admin"
    # Encrypts the provider keys saved to each account.  Leave empty to let
    # the studio generate one in the data folder (keep that folder backed up).
    keys_secret: SecretStr = SecretStr("")
    session_days: float = 30
    invite_days: float = 7
    # Failed sign-ins allowed per client address in the window below.
    login_attempts: int = 10
    login_window_minutes: float = 15

    # --------------------------------------------------------- user keys
    # Whose keys pay for provider calls (LLM, narration, images):
    #   fallback (default): the director's own keys (Settings) where given,
    #     the server's keys below for anything they left out; refused only
    #     when neither has a key the action needs.
    #   user: only the director's keys; the server's keys are never used.
    #   server: only the server's keys; keys sent by browsers are ignored.
    # DEMO_MODE=on bypasses keys entirely (deterministic demo engine).
    key_mode: Literal["fallback", "user", "server"] | None = None
    # Older switch, still honoured when KEY_MODE is unset:
    # true = user, false = server.
    require_user_keys: bool | None = None

    # ------------------------------------------------------------------ LLM
    # `auto` (default): DeepSeek when DEEPSEEK_API_KEY is set, otherwise Gemini
    # (GEMINI_API_KEY or LLM_API_KEY; URL, model and reasoning effort default to
    # the Gemini values below).  `deepseek`, `gemini`, `openai` or `custom`
    # force one provider; with them LLM_MODEL / LLM_BASE_URL / LLM_API_KEY win.
    llm_provider: Literal["auto", "deepseek", "gemini", "openai", "custom"] = "auto"
    llm_model: str | None = None
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_temperature: float = 0.75
    llm_timeout_seconds: float = 180.0
    # none | minimal | low | medium | high — for thinking models (e.g. Gemini),
    # whose hidden reasoning tokens otherwise eat into each agent's max_tokens.
    llm_reasoning_effort: str | None = None

    deepseek_api_key: str | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    gemini_api_key: str | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    gemini_model: str = "gemini-3.5-flash-lite"
    # Gemini models think by default; "low" keeps thinking from eating max_tokens.
    gemini_reasoning_effort: str = "low"

    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"

    # ------------------------------------------------------------------ TTS
    # The director can override the provider per episode; this is the default.
    tts_provider: Literal["elevenlabs", "google_chirp3"] = "elevenlabs"
    tts_speed: float = 1.0
    tts_max_chars: int = 3500

    elevenlabs_api_key: str | None = None
    elevenlabs_model: str = "eleven_v3"
    elevenlabs_base_url: str = "https://api.elevenlabs.io/v1"
    elevenlabs_output_format: str = "mp3_44100_128"

    google_tts_api_key: str | None = None
    google_tts_base_url: str = "https://texttospeech.googleapis.com/v1"
    google_tts_language_code: str = "en-US"

    # ------------------------------------------------------------------ SFX
    # Self-hosted Stable Audio 3 sidecar.  Disabled by default so a fresh
    # checkout keeps the narration-only production line.
    sfx_enabled: bool = False
    sfx_sidecar_url: str = "http://127.0.0.1:8765"
    sfx_model: str = "small-sfx"
    sfx_timeout_seconds: float = 300.0
    sfx_health_ttl_seconds: float = 30.0
    sfx_max_one_shots: int = 12
    sfx_max_ambience_beds: int = 3
    sfx_ambience_seconds: int = 24
    sfx_one_shot_max_seconds: float = 12.0
    sfx_prompt_max_chars: int = 400
    sfx_gain_one_shot_db: float = -7.0
    sfx_gain_ambience_db: float = -26.0
    sfx_mix_loudness_lufs: float = -16.0
    sfx_mix_true_peak_db: float = -1.5
    sfx_mix_bitrate: str = "192k"
    sfx_package_assets: bool = False
    sfx_steps: int = 8
    sfx_cfg_scale: float = 1.0
    sfx_api_token: str = ""
    sfx_cache_max_bytes: int = 2_000_000_000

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
    def sfx_cache_dir(self) -> Path:
        return self.resolved_data_dir / "sfx_cache"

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
        for path in (
            self.resolved_data_dir,
            self.episodes_dir,
            self.bibles_dir,
            self.sfx_cache_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)

    # ----------------------------------------------------------- LLM config
    @property
    def active_llm_provider(self) -> str:
        """The provider in use: ``auto`` picks DeepSeek if keyed, else Gemini."""
        if self.llm_provider != "auto":
            return self.llm_provider
        return "deepseek" if self.deepseek_api_key else "gemini"

    @property
    def _auto_deepseek(self) -> bool:
        # In auto mode the LLM_* overrides describe the Gemini fallback, so a
        # DeepSeek key uses DeepSeek's own settings untouched.
        return self.llm_provider == "auto" and bool(self.deepseek_api_key)

    @property
    def llm_key(self) -> str:
        provider = self.active_llm_provider
        if self._auto_deepseek:
            return self.deepseek_api_key or ""
        if provider == "deepseek":
            return self.llm_api_key or self.deepseek_api_key or ""
        if provider == "gemini":
            return self.gemini_api_key or self.llm_api_key or ""
        if provider == "openai":
            return self.llm_api_key or self.openai_api_key or ""
        return self.llm_api_key or ""

    @property
    def llm_endpoint(self) -> str:
        provider = self.active_llm_provider
        if self._auto_deepseek:
            return self.deepseek_base_url
        if self.llm_base_url:
            return self.llm_base_url
        if provider == "deepseek":
            return self.deepseek_base_url
        if provider == "gemini":
            return self.gemini_base_url
        if provider == "openai":
            return "https://api.openai.com/v1"
        return ""

    @property
    def llm_name(self) -> str:
        provider = self.active_llm_provider
        if self._auto_deepseek:
            return self.deepseek_model
        if self.llm_model:
            return self.llm_model
        if provider == "deepseek":
            return self.deepseek_model
        if provider == "gemini":
            return self.gemini_model
        if provider == "openai":
            return self.openai_model
        return "custom"

    @property
    def llm_effort(self) -> str | None:
        """Reasoning effort sent with each call (None: provider default)."""
        if self._auto_deepseek:
            return None
        if self.active_llm_provider == "gemini":
            return self.llm_reasoning_effort or self.gemini_reasoning_effort or None
        return self.llm_reasoning_effort or None

    @property
    def is_demo(self) -> bool:
        if self.demo_mode == "on":
            return True
        if self.demo_mode == "off":
            return False
        return not bool(self.llm_key)

    # ------------------------------------------------------------------- TTS
    def tts_provider_available(self, provider: str) -> bool:
        if provider == "elevenlabs":
            return bool(self.elevenlabs_api_key)
        if provider == "google_chirp3":
            return bool(self.google_tts_api_key)
        return False

    @property
    def resolved_tts_provider(self) -> str:
        """Prefer the configured default, but use whichever provider has a key."""
        if self.tts_provider_available(self.tts_provider):
            return self.tts_provider
        for provider in ("elevenlabs", "google_chirp3"):
            if self.tts_provider_available(provider):
                return provider
        return self.tts_provider

    @property
    def tts_available(self) -> bool:
        return any(
            self.tts_provider_available(provider)
            for provider in ("elevenlabs", "google_chirp3")
        )

    @property
    def sfx_available(self) -> bool:
        return bool(self.sfx_enabled and self.sfx_sidecar_url.strip())

    @property
    def tts_model(self) -> str:
        """Human-facing model label for the active provider (API/manifest)."""
        if self.resolved_tts_provider == "elevenlabs":
            return self.elevenlabs_model
        return "Chirp 3 HD"

    @property
    def images_available(self) -> bool:
        return bool(self.fal_key)

    @property
    def fal_key_resolved(self) -> str:
        return self.fal_key or ""

    @property
    def resolved_key_mode(self) -> str:
        """user, fallback or server (always server for the demo engine)."""
        if self.demo_mode == "on":
            return "server"
        if self.key_mode:
            return self.key_mode
        if self.require_user_keys is not None:
            return "user" if self.require_user_keys else "server"
        return "fallback"

    @property
    def keys_from_user(self) -> bool:
        """Browsers' keys are read (user or fallback mode)."""
        return self.resolved_key_mode != "server"

    @property
    def server_llm_available(self) -> bool:
        return bool(self.llm_key)

    def server_keys(self) -> dict[str, bool]:
        """Which shared server keys a director may fall back on (fallback mode)."""
        if self.resolved_key_mode != "fallback":
            return {"llm": False, "elevenlabs": False, "google_chirp3": False, "images": False}
        return {
            "llm": self.server_llm_available,
            "elevenlabs": self.tts_provider_available("elevenlabs"),
            "google_chirp3": self.tts_provider_available("google_chirp3"),
            "images": self.images_available,
        }

    def feature_flags(self) -> dict[str, Any]:
        return {
            "llm": not self.is_demo,
            "tts": self.tts_available,
            "tts_provider": self.resolved_tts_provider,
            "sfx": self.sfx_available,
            "sfx_model": self.sfx_model,
            "images": self.images_available,
            "demo": self.is_demo,
            "model": self.llm_name,
            "provider": self.active_llm_provider,
            # true when each director must bring keys (no shared fallback)
            "user_keys": self.resolved_key_mode == "user",
            "key_mode": self.resolved_key_mode,
            "server_keys": self.server_keys(),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
