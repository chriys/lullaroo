"""Hear a narrator before choosing it, and keep the choice on the series."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import routes
from core.config import Settings
from memory.models import SeriesConcept
from memory.store import MemoryStore
from tools.tts import TTSRequestError
from tools.voice_samples import SAMPLE_LINES, sample_text

GEORGE = "JBFqnCBsd6RMkjVDRZzb"
RACHEL = "21m00Tcm4TlvDq8ikWAM"


class FakeTTS:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail: TTSRequestError | None = None

    async def preview(self, *, text: str, out_path: Path, **kwargs: Any) -> str:
        self.calls.append({"text": text, **kwargs})
        if self.fail:
            raise self.fail
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(f"mp3:{kwargs['voice']}:{kwargs['language']}".encode())
        return text


@pytest.fixture
async def studio(tmp_path: Path) -> AsyncIterator[tuple[TestClient, FakeTTS, MemoryStore]]:
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path,
        auth_enabled=False,
        key_mode="server",
        tts_provider="elevenlabs",
        elevenlabs_api_key="server-eleven",
        demo_mode="on",
    )
    store = MemoryStore(settings)
    await store.init()
    tts = FakeTTS()
    runtime = SimpleNamespace(settings=settings, store=store, tts=tts, llm=None)
    runtime.with_keys = lambda _keys: runtime
    app = FastAPI()
    app.include_router(routes.router)
    app.state.runtime = runtime
    try:
        yield TestClient(app), tts, store
    finally:
        await store.close()


def test_sample_text_follows_the_language() -> None:
    assert sample_text("fr") == SAMPLE_LINES["fr"]
    assert sample_text("en", "  A   line  of my own ") == "A line of my own"


def test_each_sample_is_spoken_once_then_served_free(studio: Any) -> None:
    client, tts, _ = studio
    body = {"voice": GEORGE, "language": "en"}
    first = client.post("/api/voices/preview", json=body)
    second = client.post("/api/voices/preview", json=body)
    assert first.status_code == second.status_code == 200
    assert first.headers["content-type"] == "audio/mpeg"
    assert (first.headers["x-preview-cache"], second.headers["x-preview-cache"]) == ("miss", "hit")
    assert first.content == second.content == f"mp3:{GEORGE}:en".encode()
    assert len(tts.calls) == 1 and tts.calls[0]["text"] == SAMPLE_LINES["en"]

    french = client.post("/api/voices/preview", json={"voice": GEORGE, "language": "fr"})
    assert french.headers["x-preview-cache"] == "miss" and len(tts.calls) == 2
    assert tts.calls[1]["text"] == SAMPLE_LINES["fr"]


def test_preview_refuses_unknown_voices_and_explains_provider_errors(
    studio: Any, tmp_path: Path
) -> None:
    client, tts, _ = studio
    unknown = client.post("/api/voices/preview", json={"voice": "nobody"})
    assert unknown.status_code == 400 and "not available" in unknown.json()["detail"]

    tts.fail = TTSRequestError('{"detail":{"status":"quota_exceeded"}}', 401)
    broke = client.post("/api/voices/preview", json={"voice": RACHEL})
    assert broke.status_code == 402
    assert "ElevenLabs" in broke.json()["detail"]
    assert not list((tmp_path / "voice-samples").glob("*"))  # nothing half-written kept


def _concept() -> SeriesConcept:
    from agents.concept_strategist import demo_concepts
    from api.genres import public_genres

    return demo_concepts(
        engines=[public_genres()[0]],
        audience="Adults",
        platform="Podcast",
        target_length_minutes=15,
        season_length=8,
        heat=2,
        tension=4,
        humor=1,
        notes="",
        count=1,
    )[0]


def test_series_keeps_its_narrator_and_episodes_use_it(studio: Any, monkeypatch: Any) -> None:
    client, _, _ = studio
    created = client.post(
        "/api/series",
        json={"concept": _concept().model_dump(), "narrator_voice": RACHEL},
    )
    assert created.status_code == 201, created.text
    series = created.json()["series"]
    assert series["narrator_voices"] == {"elevenlabs": RACHEL}

    seen: list[Any] = []

    async def fake_launch(_request: Any, *, series_id: str, brief: Any, **_: Any) -> dict:
        seen.append(brief)
        return {"id": "ep-test"}

    monkeypatch.setattr(routes, "_launch_episode", fake_launch)
    brief = {"formula": "mystery", "goal": "a goal long enough", "tone": "tense"}
    client.post("/api/episodes", json={**brief, "series_id": series["id"]})
    assert seen[-1].voice_cast == {"NARRATOR": RACHEL}
    client.post(
        "/api/episodes", json={**brief, "series_id": series["id"], "narrator_voice": GEORGE}
    )
    assert seen[-1].voice_cast == {"NARRATOR": GEORGE}  # the brief can still override

    path = f"/api/series/{series['id']}"
    changed = client.patch(path, json={"narrator_voice": GEORGE})
    assert changed.json()["series"]["narrator_voices"] == {"elevenlabs": GEORGE}
    assert client.patch(path, json={"narrator_voice": "nobody"}).status_code == 400
    cleared = client.patch(path, json={"narrator_voice": ""})
    assert cleared.json()["series"]["narrator_voices"] == {}
