"""Provider keys supplied by the user ("bring your own key").

Keys are saved to the user's account, encrypted (see ``core.secretbox``), or
arrive as request headers when accounts are off.  During a run they live in
memory only and are never written to the checkpoint, the episode files or
the logs.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict

from core.config import Settings

# header name -> field
HEADERS: dict[str, str] = {
    "x-llm-base-url": "llm_base_url",
    "x-llm-api-key": "llm_api_key",
    "x-llm-model": "llm_model",
    "x-llm-reasoning-effort": "llm_reasoning_effort",
    "x-elevenlabs-api-key": "elevenlabs_api_key",
    "x-google-tts-api-key": "google_tts_api_key",
    "x-fal-key": "fal_key",
}
SECRET_FIELDS = ("llm_api_key", "elevenlabs_api_key", "google_tts_api_key", "fal_key")
REASONING_EFFORTS = {"none", "minimal", "low", "medium", "high"}
MAX_VALUE_LENGTH = 512


class UserKeys(BaseModel):
    model_config = ConfigDict(frozen=True)

    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    llm_reasoning_effort: str = ""
    elevenlabs_api_key: str = ""
    google_tts_api_key: str = ""
    fal_key: str = ""

    @classmethod
    def from_headers(cls, headers: Mapping[str, str]) -> UserKeys:
        values: dict[str, str] = {}
        for header, field in HEADERS.items():
            value = (headers.get(header) or "").strip()[:MAX_VALUE_LENGTH]
            if value:
                values[field] = value
        effort = values.get("llm_reasoning_effort", "").lower()
        values["llm_reasoning_effort"] = effort if effort in REASONING_EFFORTS else ""
        return cls(**values)

    @classmethod
    def from_saved(cls, data: Mapping[str, object] | None) -> UserKeys:
        """Keys saved to an account (field names, as ``model_dump`` gives them)."""
        data = data or {}
        headers = {
            header: str(data.get(field) or "") for header, field in HEADERS.items()
        }
        return cls.from_headers(headers)

    # ----------------------------------------------------------- what is set
    @property
    def has_llm(self) -> bool:
        return bool(self.llm_api_key and self.llm_base_url and self.llm_model)

    @property
    def has_tts(self) -> bool:
        return bool(self.elevenlabs_api_key or self.google_tts_api_key)

    @property
    def is_empty(self) -> bool:
        return not any(getattr(self, field) for field in type(self).model_fields)

    def missing(self, *, llm: bool, tts: bool) -> list[str]:
        gaps: list[str] = []
        if llm and not self.has_llm:
            gaps.append("an LLM key, URL and model")
        if tts and not self.has_tts:
            gaps.append("an ElevenLabs or Google TTS key")
        return gaps

    # ------------------------------------------------------------ applying
    def apply(self, settings: Settings) -> Settings:
        """Settings for one request or run.

        In ``user`` mode only these keys are used, never the server's.  In
        ``fallback`` mode each part (writing model, narration, pictures) uses
        these keys when given and keeps the server's otherwise.
        """
        fallback = settings.resolved_key_mode == "fallback"
        update: dict[str, Any] = {}
        if self.has_llm or not fallback:
            update.update(
                {
                    "llm_provider": "custom",
                    "llm_base_url": self.llm_base_url or None,
                    "llm_api_key": self.llm_api_key or None,
                    "llm_model": self.llm_model or None,
                    "llm_reasoning_effort": self.llm_reasoning_effort or None,
                    "deepseek_api_key": None,
                    "gemini_api_key": None,
                    "openai_api_key": None,
                }
            )
            if settings.demo_mode != "on":
                update["demo_mode"] = "off"
        if self.has_tts or not fallback:
            update["elevenlabs_api_key"] = self.elevenlabs_api_key or None
            update["google_tts_api_key"] = self.google_tts_api_key or None
        if self.fal_key or not fallback:
            update["fal_key"] = self.fal_key or None
        return settings.model_copy(update=update)

    def redact(self, text: str) -> str:
        """Remove any of these keys from text bound for storage or the UI."""
        for field in SECRET_FIELDS:
            secret = getattr(self, field)
            if secret and len(secret) >= 6:
                text = text.replace(secret, "[key hidden]")
        return text

    def __repr__(self) -> str:
        shown = {
            field: ("***" if field in SECRET_FIELDS and getattr(self, field) else getattr(self, field))
            for field in type(self).model_fields
        }
        return f"UserKeys({shown})"

    __str__ = __repr__
