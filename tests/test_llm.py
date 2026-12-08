"""LLM gateway request-shaping regressions."""

from __future__ import annotations

from typing import Any

import pytest

from core.config import Settings
from core.llm import LLMGateway


class FakeChat:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}

    def bind(self, **kwargs: Any) -> FakeChat:
        self.kwargs = kwargs
        return self

    async def ainvoke(self, _messages: Any) -> Any:
        class Response:
            content = "hello"
            usage_metadata = {"input_tokens": 3, "output_tokens": 2}
            response_metadata: dict[str, Any] = {}

        return Response()


def gateway_with(fake: FakeChat) -> LLMGateway:
    settings = Settings(demo_mode="off", llm_api_key="test-key")
    gateway = LLMGateway(settings)
    gateway._client = fake  # type: ignore[assignment]
    return gateway


@pytest.mark.asyncio
async def test_text_generation_does_not_send_none_response_format() -> None:
    fake = FakeChat()
    gateway = gateway_with(fake)
    text = await gateway._complete(
        node="script_writer",
        system="system",
        user="user",
        temperature=0.7,
        max_tokens=1200,
        json_mode=False,
    )
    assert text == "hello"
    assert "response_format" not in fake.kwargs


@pytest.mark.asyncio
async def test_json_generation_requests_json_object() -> None:
    fake = FakeChat()
    gateway = gateway_with(fake)
    await gateway._complete(
        node="outline_critic",
        system="system",
        user="user",
        temperature=0.2,
        max_tokens=None,
        json_mode=True,
    )
    assert fake.kwargs["response_format"] == {"type": "json_object"}
    assert "max_tokens" not in fake.kwargs
