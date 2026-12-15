"""Check the director's provider keys with the cheapest call each one offers.

Nothing here is stored or logged: keys come in with the request and results go
back with the response, with any key text removed.
"""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from core.config import Settings
from core.keys import UserKeys

TIMEOUT = httpx.Timeout(25.0, connect=10.0)


def _result(ok: bool, detail: str) -> dict[str, Any]:
    return {"ok": ok, "detail": detail}


def _failure(response: httpx.Response) -> str:
    text = response.text.strip().replace("\n", " ")
    return f"{response.status_code}: {text[:220]}" if text else str(response.status_code)


async def _check_llm(client: httpx.AsyncClient, keys: UserKeys) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": keys.llm_model,
        "messages": [{"role": "user", "content": "Reply with the word OK."}],
        "max_tokens": 16,
    }
    if keys.llm_reasoning_effort:
        payload["reasoning_effort"] = keys.llm_reasoning_effort
    url = keys.llm_base_url.rstrip("/") + "/chat/completions"
    response = await client.post(
        url, json=payload, headers={"Authorization": f"Bearer {keys.llm_api_key}"}
    )
    if response.status_code == 200:
        return _result(True, f"{keys.llm_model} answered")
    return _result(False, _failure(response))


async def _check_elevenlabs(
    client: httpx.AsyncClient, keys: UserKeys, settings: Settings
) -> dict[str, Any]:
    url = settings.elevenlabs_base_url.rstrip("/") + "/user/subscription"
    response = await client.get(url, headers={"xi-api-key": keys.elevenlabs_api_key})
    if response.status_code != 200:
        if "missing_permissions" in response.text:
            # A restricted key: ElevenLabs recognised it, it just cannot read the account.
            return _result(True, "Key accepted (restricted: remaining credits not shown)")
        return _result(False, _failure(response))
    data = response.json()
    used, limit = data.get("character_count"), data.get("character_limit")
    if isinstance(used, int) and isinstance(limit, int):
        return _result(True, f"{max(limit - used, 0):,} characters left this month")
    return _result(True, "Key accepted")


async def _check_google(
    client: httpx.AsyncClient, keys: UserKeys, settings: Settings
) -> dict[str, Any]:
    url = settings.google_tts_base_url.rstrip("/") + "/voices"
    response = await client.get(
        url,
        params={"languageCode": settings.google_tts_language_code},
        headers={"X-Goog-Api-Key": keys.google_tts_api_key},
    )
    if response.status_code == 200:
        return _result(True, "Key accepted")
    return _result(False, _failure(response))


async def _guard(check: Any, keys: UserKeys) -> dict[str, Any]:
    try:
        result = await check
    except httpx.HTTPError as exc:
        result = _result(False, f"Could not reach the provider: {type(exc).__name__}")
    except ValueError as exc:
        result = _result(False, f"Unexpected answer: {exc}")
    result["detail"] = keys.redact(str(result["detail"]))
    return result


async def check_keys(keys: UserKeys, settings: Settings) -> dict[str, dict[str, Any]]:
    results: dict[str, dict[str, Any]] = {}
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        checks: dict[str, Any] = {}
        if keys.has_llm:
            checks["llm"] = _check_llm(client, keys)
        elif keys.llm_api_key or keys.llm_base_url or keys.llm_model:
            results["llm"] = _result(False, "Fill in the URL, model and key")
        if keys.elevenlabs_api_key:
            checks["elevenlabs"] = _check_elevenlabs(client, keys, settings)
        if keys.google_tts_api_key:
            checks["google_tts"] = _check_google(client, keys, settings)
        done = await asyncio.gather(*(_guard(check, keys) for check in checks.values()))
        results.update(dict(zip(checks, done, strict=True)))
    if keys.fal_key:
        results["fal"] = _result(True, "Saved — checked on the first image it makes")
    return results
