"""Turn provider failures (no credit, quota, bad key) into messages a director can act on.

Providers phrase the same problem many ways: DeepSeek answers ``402
Insufficient Balance``, OpenAI ``429 insufficient_quota``, Gemini ``429
RESOURCE_EXHAUSTED``, ElevenLabs ``quota_exceeded``, fal.ai ``Exhausted
balance``.  ``explain`` maps them onto three kinds with one clear message each.
"""

from __future__ import annotations

from typing import Literal
from urllib.parse import urlparse

Kind = Literal["credit", "limit", "key", "busy"]

CREDIT_MARKERS = (
    "insufficient balance",
    "insufficient_balance",
    "insufficient_quota",
    "exceeded your current quota",
    "quota_exceeded",
    "credit balance is too low",
    "insufficient credits",
    "not enough credits",
    "exhausted balance",
    "payment required",
    "billing_disabled",
    "billing to be enabled",
    "out of credits",
)
LIMIT_MARKERS = ("resource_exhausted", "rate limit", "rate_limit", "too many requests", "quota")
BUSY_STATUSES = {500, 502, 503, 504, 529}
BUSY_MARKERS = ("overloaded", "unavailable", "high demand")
KEY_MARKERS = (
    "invalid api key",
    "invalid_api_key",
    "incorrect api key",
    "api key not valid",
    "valid api key",
    "authentication",
    "unauthorized",
)

TOP_UP = {
    "DeepSeek": "https://platform.deepseek.com/top_up",
    "OpenAI": "https://platform.openai.com/settings/organization/billing",
    "Gemini": "https://aistudio.google.com/usage",
    "Groq": "https://console.groq.com/settings/billing",
    "OpenRouter": "https://openrouter.ai/settings/credits",
    "Mistral": "https://console.mistral.ai/billing",
    "ElevenLabs": "https://elevenlabs.io/app/subscription",
    "Google Cloud TTS": "https://console.cloud.google.com/billing",
    "fal.ai": "https://fal.ai/dashboard/billing",
}


class ProviderError(RuntimeError):
    """A provider refused for a reason the director must fix (credit, quota, key)."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        kind: Kind,
        role: str = "",
        status: int | None = None,
        text: str = "",
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.kind = kind
        self.role = role
        self.status = status
        self.text = text

    def restated(self, then: str) -> ProviderError:
        """The same problem, ending with a different next step."""
        return (
            explain(self.status, self.text, provider=self.provider, role=self.role, then=then)
            or self
        )


def llm_provider_name(base_url: str) -> str:
    host = (urlparse(base_url).hostname or base_url or "").lower()
    for marker, name in (
        ("deepseek", "DeepSeek"),
        ("googleapis", "Gemini"),
        ("openai.com", "OpenAI"),
        ("groq", "Groq"),
        ("openrouter", "OpenRouter"),
        ("mistral", "Mistral"),
    ):
        if marker in host:
            return name
    return host or "the writing model"


def classify(status: int | None, text: str) -> Kind | None:
    lowered = (text or "").lower()
    if status == 402 or any(marker in lowered for marker in CREDIT_MARKERS):
        return "credit"
    if status == 429 or any(marker in lowered for marker in LIMIT_MARKERS):
        return "limit"
    if status in {401, 403} or any(marker in lowered for marker in KEY_MARKERS):
        return "key"
    if status in BUSY_STATUSES or any(marker in lowered for marker in BUSY_MARKERS):
        return "busy"
    return None


RETRY = "retry from the checkpoint — nothing already made is lost"


def explain(
    status: int | None, text: str, *, provider: str, role: str, then: str = RETRY
) -> ProviderError | None:
    """A ``ProviderError`` with a clear message, or None for other failures."""
    kind = classify(status, text)
    if kind is None:
        return None
    where = TOP_UP.get(provider)
    if kind == "credit":
        message = (
            f"Out of credit: your {provider} account ({role}) has no balance left. "
            + (f"Top up at {where}, " if where else "Add credit, ")
            + f"then {then}."
        )
    elif kind == "limit":
        message = (
            f"Usage limit reached on {provider} ({role}): the key hit its rate limit or "
            "daily free quota. Wait a little (free quotas reset daily) or upgrade the "
            f"plan, then {then}."
        )
    elif kind == "busy":
        message = (
            f"{provider} is temporarily unavailable ({role}): its servers are overloaded "
            f"or down for a moment. Wait a minute, then {then}."
        )
    else:
        message = (
            f"{provider} rejected the API key ({role}). Check the key"
            f" (Settings, or the server's .env), then {then}."
        )
    return ProviderError(message, provider=provider, kind=kind, role=role, status=status, text=text)


def error_text(exc: BaseException) -> str:
    """The exception message plus the provider's response body.

    Some providers (Gemini's OpenAI-compatible endpoint) wrap their error in
    a JSON list the OpenAI SDK cannot read, so the message is only
    ``Error code: 400`` and the reason lives in the body alone.
    """
    text = str(exc)
    response = getattr(exc, "response", None)
    try:
        body = response.text if response is not None else ""
    except Exception:  # streamed or closed responses
        body = ""
    if body and body not in text:
        text = f"{text} {body[:2000]}"
    return text


def status_of(exc: BaseException) -> int | None:
    for name in ("status_code", "status"):
        value = getattr(exc, name, None)
        if isinstance(value, int):
            return value
    return None
