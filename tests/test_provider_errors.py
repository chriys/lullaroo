"""Out of credit, over quota or a bad key: the director gets one clear message."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
from openai import APIStatusError

from core.config import Settings
from core.llm import LLMGateway
from core.provider_errors import ProviderError, classify, explain, llm_provider_name
from memory.models import TTSSegment
from tools.tts import TTSRequestError, TTSTool


@pytest.mark.parametrize(
    ("status", "text", "kind"),
    [
        (402, "Insufficient Balance", "credit"),  # DeepSeek
        (429, "You exceeded your current quota (insufficient_quota)", "credit"),  # OpenAI
        (429, '{"status": "RESOURCE_EXHAUSTED"}', "limit"),  # Gemini free tier
        (401, '{"detail":{"status":"quota_exceeded"}}', "credit"),  # ElevenLabs
        (401, '{"detail":{"status":"invalid_api_key"}}', "key"),  # ElevenLabs
        (403, "User is locked. Reason: Exhausted balance.", "credit"),  # fal.ai
        (403, "This API method requires billing to be enabled.", "credit"),  # Google
        (503, "The model is overloaded. Please try again later.", "busy"),  # Gemini
        (418, "teapot", None),
    ],
)
def test_providers_are_classified(status: int, text: str, kind: str | None) -> None:
    assert classify(status, text) == kind


def test_credit_message_names_the_provider_and_the_way_back() -> None:
    problem = explain(402, "Insufficient Balance", provider="DeepSeek", role="writing model")
    assert problem is not None and problem.kind == "credit"
    message = str(problem)
    assert message.startswith("Out of credit")
    assert "DeepSeek" in message and "platform.deepseek.com" in message
    assert "retry from the checkpoint" in message
    assert llm_provider_name("https://api.deepseek.com") == "DeepSeek"


class _Refusing:
    def __init__(self, status: int, text: str) -> None:
        self.status, self.text = status, text

    def bind(self, **_: Any) -> _Refusing:
        return self

    async def ainvoke(self, *_: Any, **__: Any) -> Any:
        request = httpx.Request("POST", "https://api.deepseek.com/chat/completions")
        raise APIStatusError(
            self.text, response=httpx.Response(self.status, request=request), body=None
        )


async def test_llm_gateway_turns_402_into_a_clear_error_without_retrying() -> None:
    settings = Settings(
        _env_file=None, llm_provider="deepseek", deepseek_api_key="k", demo_mode="off"
    )
    gateway = LLMGateway(settings)
    refusing = _Refusing(402, "Error code: 402 - Insufficient Balance")
    gateway._client = refusing  # type: ignore[assignment]
    with pytest.raises(ProviderError) as caught:
        await gateway.generate_text(node="architect", system="s", user="u")
    assert caught.value.kind == "credit" and "DeepSeek" in str(caught.value)


async def test_narration_stops_with_a_clear_error_when_credits_run_out(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path, elevenlabs_api_key="k")
    tool = TTSTool(settings)
    calls = 0

    async def out_of_quota(*_: Any, **__: Any) -> None:
        nonlocal calls
        calls += 1
        raise TTSRequestError('TTS 401: {"detail":{"status":"quota_exceeded"}}', 401)

    tool._speak = out_of_quota  # type: ignore[method-assign]
    segments = [TTSSegment(text=f"Line number {index}.") for index in range(5)]
    with pytest.raises(ProviderError) as caught:
        await tool.synthesize(
            title="t", segments=segments, episode_dir=tmp_path, provider="elevenlabs"
        )
    assert caught.value.kind == "credit" and "ElevenLabs" in str(caught.value)
    assert calls == 1  # stopped at once instead of rendering a silent episode


class _GeminiBadKey:
    """Gemini's OpenAI endpoint: a 400 whose reason sits in a JSON list body."""

    def bind(self, **_kwargs: Any) -> _GeminiBadKey:
        return self

    async def ainvoke(self, _messages: Any) -> Any:
        request = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/openai/")
        body = '[{"error": {"code": 400, "message": "Please pass a valid API key", "status": "INVALID_ARGUMENT"}}]'
        raise APIStatusError(
            "Error code: 400",
            response=httpx.Response(400, request=request, text=body),
            body=None,
        )


async def test_gemini_bad_key_400_reads_the_body_and_says_so() -> None:
    settings = Settings(_env_file=None, llm_provider="gemini", gemini_api_key="k", demo_mode="off")
    gateway = LLMGateway(settings)
    gateway._client = _GeminiBadKey()  # type: ignore[assignment]
    with pytest.raises(ProviderError) as caught:
        await gateway.generate_json(
            node="concept_strategist", system="s", user="u", schema=TTSSegment
        )
    assert caught.value.kind == "key" and "Gemini" in str(caught.value)


class _BusyThenFine:
    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    def bind(self, **_kwargs: Any) -> _BusyThenFine:
        return self

    async def ainvoke(self, _messages: Any) -> Any:
        self.calls += 1
        if self.calls <= self.failures:
            request = httpx.Request(
                "POST", "https://generativelanguage.googleapis.com/v1beta/openai/"
            )
            raise APIStatusError(
                "Error code: 503 - The model is overloaded.",
                response=httpx.Response(503, request=request),
                body=None,
            )
        from langchain_core.messages import AIMessage

        return AIMessage(content="fine")


async def test_busy_provider_is_retried_then_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    from core import llm as llm_module

    waits: list[float] = []

    async def no_sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(llm_module.asyncio, "sleep", no_sleep)
    settings = Settings(_env_file=None, llm_provider="gemini", gemini_api_key="k", demo_mode="off")

    gateway = LLMGateway(settings)
    gateway._client = _BusyThenFine(failures=2)  # type: ignore[assignment]
    assert await gateway.generate_text(node="writer", system="s", user="u") == "fine"
    assert waits == list(llm_module.BUSY_RETRY_SECONDS)

    gateway = LLMGateway(settings)
    gateway._client = _BusyThenFine(failures=9)  # type: ignore[assignment]
    with pytest.raises(ProviderError) as caught:
        await gateway.generate_text(node="writer", system="s", user="u")
    assert caught.value.kind == "busy"
    assert gateway._client.calls == 3  # type: ignore[attr-defined]
