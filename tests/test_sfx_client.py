"""SFX client: payload, cache, retries and graceful skips."""

from __future__ import annotations

import io
import wave

import httpx
import pytest

from core.config import Settings
from memory.models import SFXCue
from tools.sfx import SFXError, SFXTool


def wav_bytes(seconds: float = 0.5, rate: int = 44_100) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * int(rate * seconds) * 2)
    return buffer.getvalue()


def make_settings(tmp_path, **overrides) -> Settings:
    base = {
        "data_dir": tmp_path,
        "sfx_enabled": True,
        "sfx_sidecar_url": "http://sfx.test",
        "sfx_cache_max_bytes": 10_000_000,
    }
    base.update(overrides)
    return Settings(**base)


def cue(cue_id: str = "one-01") -> SFXCue:
    return SFXCue(
        id=cue_id,
        kind="one_shot",
        prompt="rain on a tin roof",
        duration_s=0.5,
        seed=7,
    )


async def test_generate_writes_asset_and_cache(tmp_path) -> None:
    seen: list[httpx.Request] = []
    blob = wav_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=blob, headers={"content-type": "audio/wav"})

    tool = SFXTool(make_settings(tmp_path), transport=httpx.MockTransport(handler))
    episode_dir = tmp_path / "episode"
    episode_dir.mkdir()
    result = await tool.generate(cue(), episode_dir)

    assert result.path.is_file()
    assert result.asset.source == "generated"
    assert result.asset.path == "audio/sfx/one-01.wav"
    assert result.asset.seed == 7
    assert len(seen) == 1
    payload = seen[0].content.decode()
    assert "rain on a tin roof" in payload
    assert "duration_s" in payload
    assert list((tmp_path / "sfx_cache").glob("*.wav"))
    await tool.close()


async def test_cache_survives_offline_sidecar(tmp_path) -> None:
    blob = wav_bytes()

    def online(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=blob, headers={"content-type": "audio/wav"})

    settings = make_settings(tmp_path)
    tool = SFXTool(settings, transport=httpx.MockTransport(online))
    episode_dir = tmp_path / "episode"
    episode_dir.mkdir()
    first = await tool.generate(cue(), episode_dir)
    assert first.from_cache is False

    def offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sidecar down", request=request)

    cached = SFXTool(settings, transport=httpx.MockTransport(offline))
    second = await cached.generate(cue(), episode_dir)
    assert second.from_cache is True
    assert second.asset.source == "cache"
    assert second.path.is_file()
    await tool.close()
    await cached.close()


async def test_retries_then_succeeds(tmp_path) -> None:
    calls = {"count": 0}
    blob = wav_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] < 3:
            return httpx.Response(503, headers={"Retry-After": "0"})
        return httpx.Response(200, content=blob, headers={"content-type": "audio/wav"})

    tool = SFXTool(make_settings(tmp_path), transport=httpx.MockTransport(handler))
    episode_dir = tmp_path / "episode"
    episode_dir.mkdir()
    result = await tool.generate(cue(), episode_dir)
    assert result.path.is_file()
    assert calls["count"] == 3
    await tool.close()


async def test_does_not_retry_client_errors(tmp_path) -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(400, text="bad prompt")

    tool = SFXTool(make_settings(tmp_path), transport=httpx.MockTransport(handler))
    episode_dir = tmp_path / "episode"
    episode_dir.mkdir()
    with pytest.raises(SFXError):
        await tool.generate(cue(), episode_dir)
    assert calls["count"] == 1
    await tool.close()


async def test_rejects_non_wav_response(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not a wav", headers={"content-type": "audio/wav"})

    tool = SFXTool(make_settings(tmp_path), transport=httpx.MockTransport(handler))
    episode_dir = tmp_path / "episode"
    episode_dir.mkdir()
    with pytest.raises(SFXError):
        await tool.generate(cue(), episode_dir)
    assert not list((tmp_path / "sfx_cache").glob("*.wav"))
    await tool.close()


async def test_generate_many_skips_failures(tmp_path) -> None:
    blob = wav_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode()
        if "fail" in body:
            return httpx.Response(400, text="nope")
        return httpx.Response(200, content=blob, headers={"content-type": "audio/wav"})

    tool = SFXTool(make_settings(tmp_path), transport=httpx.MockTransport(handler))
    episode_dir = tmp_path / "episode"
    episode_dir.mkdir()
    good = cue("one-01")
    bad = cue("one-02").model_copy(update={"prompt": "fail this one"})
    batch = await tool.generate_many([good, bad], episode_dir)
    assert len(batch.assets) == 1
    assert len(batch.skipped) == 1
    assert batch.skipped[0]["id"] == "one-02"
    assert batch.notes
    await tool.close()


async def test_prune_cache_keeps_under_limit(tmp_path) -> None:
    blob = wav_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=blob, headers={"content-type": "audio/wav"})

    settings = make_settings(tmp_path, sfx_cache_max_bytes=1)
    tool = SFXTool(settings, transport=httpx.MockTransport(handler))
    episode_dir = tmp_path / "episode"
    episode_dir.mkdir()
    await tool.generate(cue("one-01"), episode_dir)
    await tool.generate(cue("one-02"), episode_dir)
    tool.prune_cache()
    assert len(list((tmp_path / "sfx_cache").glob("*.wav"))) == 0
    assert (episode_dir / "audio" / "sfx" / "one-01.wav").is_file()
    await tool.close()
