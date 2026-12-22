"""Provider-agnostic LLM gateway.

Every agent talks to this gateway instead of a vendor SDK.  Swapping models is
a one-line environment change (``LLM_PROVIDER`` / ``LLM_MODEL``).  The gateway
also records token usage per episode and repairs malformed JSON responses once
before failing, which keeps long graph runs resilient.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import time
from collections import defaultdict
from contextvars import ContextVar
from typing import Any, TypeVar

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from openai import APIStatusError
from pydantic import BaseModel, ValidationError
from typing_extensions import TypedDict

from core.config import Settings
from core.language import with_language_directive
from core.logging import get_logger
from core.provider_errors import error_text, explain, llm_provider_name
from core.utils import JsonParseError, extract_json, truncate

logger = get_logger("lullaroo.llm")

# Waits before retrying a provider that says it is overloaded (503, 529).
BUSY_RETRY_SECONDS: tuple[float, ...] = (3.0, 8.0)

ModelT = TypeVar("ModelT", bound=BaseModel)


class LLMError(RuntimeError):
    """Raised when the model cannot produce a usable answer."""


class UsageRecord(TypedDict):
    calls: int
    prompt_tokens: int
    completion_tokens: int
    latency_s: float
    by_node: dict[str, int]


class _Usage:
    def __init__(self) -> None:
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.latency_s = 0.0
        self.by_node: dict[str, int] = defaultdict(int)

    def record(self, node: str, prompt: int, completion: int, latency: float) -> None:
        self.calls += 1
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        self.latency_s += latency
        self.by_node[node] += prompt + completion

    def snapshot(self) -> UsageRecord:
        return {
            "calls": self.calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "latency_s": round(self.latency_s, 2),
            "by_node": dict(self.by_node),
        }


_usage_episode: ContextVar[str | None] = ContextVar("llm_usage_episode", default=None)


@contextlib.contextmanager
def usage_scope(episode_id: str):
    """Attribute every LLM call inside this context to ``episode_id``."""
    token = _usage_episode.set(episode_id)
    try:
        yield
    finally:
        _usage_episode.reset(token)


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for block in content:
            if isinstance(block, str):
                chunks.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                chunks.append(str(block.get("text", "")))
        return "".join(chunks)
    return str(content)


def _token_usage(response: Any) -> tuple[int, int]:
    usage = getattr(response, "usage_metadata", None)
    if isinstance(usage, dict) and usage:
        return int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
    meta = getattr(response, "response_metadata", {}) or {}
    raw = meta.get("token_usage") or meta.get("usage") or {}
    return int(raw.get("prompt_tokens", 0)), int(raw.get("completion_tokens", 0))


class LLMGateway:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: ChatOpenAI | None = None
        self._usage: dict[str, _Usage] = defaultdict(_Usage)

    # ------------------------------------------------------------- lifecycle
    @property
    def available(self) -> bool:
        return not self.settings.is_demo and bool(self.settings.llm_key)

    def _client_or_raise(self) -> ChatOpenAI:
        if self._client is None:
            if not self.settings.llm_key:
                raise LLMError("No LLM API key configured")
            self._client = ChatOpenAI(
                model=self.settings.llm_name,
                api_key=self.settings.llm_key,  # type: ignore[arg-type]
                base_url=self.settings.llm_endpoint or None,
                temperature=self.settings.llm_temperature,
                timeout=self.settings.llm_timeout_seconds,
                max_retries=2,
                streaming=False,
                reasoning_effort=self.settings.llm_effort,
            )
        return self._client

    # ----------------------------------------------------------------- usage
    def usage_for(self, episode_id: str | None) -> UsageRecord:
        if not episode_id or episode_id not in self._usage:
            return _Usage().snapshot()
        return self._usage[episode_id].snapshot()

    def _record_usage(self, node: str, prompt: int, completion: int, latency: float) -> None:
        episode_id = _usage_episode.get()
        if episode_id:
            self._usage[episode_id].record(node, prompt, completion, latency)

    # ------------------------------------------------------------- invocation
    async def _complete(
        self,
        *,
        node: str,
        system: str,
        user: str,
        temperature: float | None,
        max_tokens: int | None,
        json_mode: bool,
    ) -> str:
        client = self._client_or_raise()
        bind_kwargs: dict[str, Any] = {
            "temperature": (self.settings.llm_temperature if temperature is None else temperature)
        }
        if max_tokens is not None:
            bind_kwargs["max_tokens"] = max_tokens
        if json_mode:
            bind_kwargs["response_format"] = {"type": "json_object"}
        chat = client.bind(**bind_kwargs)
        system = with_language_directive(system)
        started = time.perf_counter()
        logger.info("agent=%s model=%s start", node, self.settings.llm_name)
        for wait in (*BUSY_RETRY_SECONDS, None):
            try:
                response = await chat.ainvoke(
                    [SystemMessage(content=system), HumanMessage(content=user)]
                )
                break
            except APIStatusError as exc:
                text = error_text(exc)
                problem = explain(
                    exc.status_code,
                    text,
                    provider=llm_provider_name(self.settings.llm_endpoint),
                    role="writing model",
                )
                if problem is None:
                    logger.warning(
                        "agent=%s provider error %s: %s", node, exc.status_code, text[:500]
                    )
                    raise
                if problem.kind == "busy" and wait is not None:
                    # Overloads pass in seconds; a short wait beats failing the step.
                    logger.warning("agent=%s provider busy, retrying in %.0fs", node, wait)
                    await asyncio.sleep(wait)
                    continue
                logger.warning("agent=%s provider refused: %s", node, problem.kind)
                raise problem from exc
        latency = time.perf_counter() - started
        text = _content_to_text(response.content).strip()
        prompt_tokens, completion_tokens = _token_usage(response)
        self._record_usage(node, prompt_tokens, completion_tokens, latency)
        logger.info(
            "agent=%s model=%s done tokens=%d+%d %.1fs",
            node,
            self.settings.llm_name,
            prompt_tokens,
            completion_tokens,
            latency,
        )
        if not text:
            raise LLMError(f"Agent {node} returned an empty response")
        return text

    async def generate_text(
        self,
        *,
        node: str,
        system: str,
        user: str,
        temperature: float | None = None,
        max_tokens: int | None = 6000,
        attempts: int = 2,
    ) -> str:
        last_error: Exception | None = None
        for attempt in range(attempts):
            try:
                return await self._complete(
                    node=node,
                    system=system,
                    user=user,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=False,
                )
            except LLMError as exc:
                last_error = exc
                logger.warning("agent=%s empty response (attempt %d)", node, attempt + 1)
        raise LLMError(f"Agent {node} failed: {last_error}")

    async def generate_json(
        self,
        *,
        node: str,
        system: str,
        user: str,
        schema: type[ModelT],
        temperature: float | None = None,
        max_tokens: int | None = 4000,
        attempts: int = 3,
    ) -> ModelT:
        schema_json = json.dumps(schema.model_json_schema(), ensure_ascii=False)
        system_with_schema = (
            f"{system}\n\nRespond with one JSON object that validates against this "
            f"JSON Schema. No markdown fences, no commentary.\n\nJSON Schema:\n{schema_json}"
        )
        prompt = user
        last_error: Exception | None = None
        for attempt in range(attempts):
            raw = ""
            try:
                raw = await self._complete(
                    node=node,
                    system=system_with_schema,
                    user=prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    json_mode=True,
                )
                data = extract_json(raw)
                return schema.model_validate(data)
            except (JsonParseError, ValidationError, LLMError) as exc:
                last_error = exc
                logger.warning(
                    "agent=%s invalid JSON (attempt %d/%d): %s",
                    node,
                    attempt + 1,
                    attempts,
                    truncate(str(exc), 220),
                )
                prompt = (
                    f"{user}\n\nYour previous answer could not be parsed.\n"
                    f"Previous answer:\n{truncate(raw, 2500)}\n\n"
                    f"Error: {truncate(str(exc), 600)}\n"
                    "Return ONLY a corrected JSON object matching the schema."
                )
        raise LLMError(f"Agent {node} could not produce valid JSON: {last_error}")
