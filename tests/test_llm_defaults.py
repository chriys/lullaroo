"""Default writing model: DeepSeek when its key is set, otherwise Gemini."""

from __future__ import annotations

from typing import Any

from core.config import Settings

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


def settings(**values: Any) -> Settings:
    return Settings(_env_file=None, **values)


def test_nothing_configured_defaults_to_gemini_in_demo() -> None:
    s = settings()
    assert s.active_llm_provider == "gemini"
    assert (s.llm_endpoint, s.llm_name, s.llm_effort) == (GEMINI_URL, "gemini-3.5-flash-lite", "low")
    assert s.is_demo  # no key at all


def test_a_gemini_key_alone_uses_the_gemini_defaults() -> None:
    for s in (settings(llm_api_key="g-key"), settings(gemini_api_key="g-key")):
        assert s.active_llm_provider == "gemini"
        assert (s.llm_key, s.llm_endpoint, s.llm_name) == ("g-key", GEMINI_URL, "gemini-3.5-flash-lite")
        assert s.llm_effort == "low" and not s.is_demo


def test_deepseek_takes_precedence_over_gemini() -> None:
    s = settings(
        deepseek_api_key="d-key",
        llm_api_key="g-key",
        llm_model="gemini-3.5-flash-lite",
        llm_base_url=GEMINI_URL,
        llm_reasoning_effort="low",
    )
    assert s.active_llm_provider == "deepseek"
    assert (s.llm_key, s.llm_endpoint, s.llm_name) == (
        "d-key",
        "https://api.deepseek.com",
        "deepseek-chat",
    )
    assert s.llm_effort is None  # Gemini's thinking setting is not sent to DeepSeek


def test_explicit_providers_keep_their_overrides() -> None:
    custom = settings(llm_provider="custom", llm_api_key="k", llm_base_url="https://x/v1", llm_model="m")
    assert (custom.llm_endpoint, custom.llm_name, custom.llm_effort) == ("https://x/v1", "m", None)
    forced = settings(llm_provider="gemini", deepseek_api_key="d-key", llm_api_key="g-key")
    assert forced.active_llm_provider == "gemini" and forced.llm_key == "g-key"
    deepseek = settings(llm_provider="deepseek", deepseek_api_key="d", llm_model="deepseek-reasoner")
    assert deepseek.llm_name == "deepseek-reasoner"
