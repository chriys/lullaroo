"""Bring your own key: user keys drive every provider call and are never stored."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routes import _user_keys, router
from core.config import Settings
from core.keys import UserKeys
from core.llm import LLMGateway
from graph.runner import RunManager, _add_usage
from graph.runtime import Runtime
from memory.store import MemoryStore
from tools.artifacts import ArtifactStore
from tools.images import ImageTool
from tools.sfx import SFXTool
from tools.tts import TTSTool
from tools.video import VideoTool

LLM_SECRET = "sk-user-llm-0123456789"
VOICE_SECRET = "el-user-voice-0123456789"
HEADERS = {
    "X-LLM-Base-URL": "https://llm.example/v1",
    "X-LLM-API-Key": LLM_SECRET,
    "X-LLM-Model": "model-x",
    "X-LLM-Reasoning-Effort": "LOW",
    "X-ElevenLabs-API-Key": VOICE_SECRET,
}


def server_settings(tmp_path: Path, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "data_dir": tmp_path,
        "auth_enabled": False,  # accounts are covered in test_auth.py
        "require_user_keys": True,
        "demo_mode": "auto",
        "llm_provider": "deepseek",
        "deepseek_api_key": "server-deepseek",
        "elevenlabs_api_key": "server-eleven",
        "google_tts_api_key": "server-google",
        "fal_key": "server-fal",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # never the developer's real .env


def test_headers_are_parsed_and_secrets_never_printed() -> None:
    keys = UserKeys.from_headers({key.lower(): value for key, value in HEADERS.items()})
    assert keys.has_llm and keys.has_tts
    assert keys.llm_reasoning_effort == "low"
    assert LLM_SECRET not in repr(keys) and VOICE_SECRET not in str(keys)
    assert UserKeys.from_headers({"x-llm-reasoning-effort": "huge"}).llm_reasoning_effort == ""


def test_user_keys_replace_every_server_key(tmp_path: Path) -> None:
    keys = UserKeys(
        llm_base_url="https://llm.example/v1",
        llm_api_key=LLM_SECRET,
        llm_model="model-x",
        google_tts_api_key="user-google",
    )
    settings = keys.apply(server_settings(tmp_path))
    assert settings.llm_key == LLM_SECRET
    assert settings.llm_endpoint == "https://llm.example/v1"
    assert settings.llm_name == "model-x"
    assert not settings.is_demo
    assert not settings.tts_provider_available("elevenlabs")
    assert settings.resolved_tts_provider == "google_chirp3"
    assert not settings.images_available


async def test_demo_mode_needs_no_keys(tmp_path: Path) -> None:
    settings = server_settings(tmp_path, demo_mode="on")
    assert not settings.keys_from_user
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(runtime=SimpleNamespace(settings=settings))),
        headers={},
    )
    assert await _user_keys(request) is None  # type: ignore[arg-type]


def test_redact_hides_keys_in_text() -> None:
    keys = UserKeys(llm_api_key=LLM_SECRET, elevenlabs_api_key=VOICE_SECRET)
    text = keys.redact(f"401 Incorrect API key provided: {LLM_SECRET} / {VOICE_SECRET}")
    assert LLM_SECRET not in text and VOICE_SECRET not in text
    assert "[key hidden]" in text


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.state.runtime = SimpleNamespace(settings=server_settings(tmp_path))
    return TestClient(app)


def test_provider_routes_refuse_requests_without_keys(client: TestClient) -> None:
    ideas = client.post("/api/series/ideas", json={"engine_ids": ["x"]})
    assert ideas.status_code == 401
    assert "Settings" in ideas.json()["detail"]
    episode = client.post(
        "/api/episodes", json={"formula": "mystery", "goal": "a goal long enough", "tone": "tense"}
    )
    assert episode.status_code == 401


def test_episode_needs_a_narration_key_too(client: TestClient) -> None:
    only_llm = {key: value for key, value in HEADERS.items() if "ElevenLabs" not in key}
    response = client.post(
        "/api/episodes",
        json={"formula": "mystery", "goal": "a goal long enough", "tone": "tense"},
        headers=only_llm,
    )
    assert response.status_code == 401
    assert "ElevenLabs or Google" in response.json()["detail"]


def test_usage_adds_up_across_resumed_runs() -> None:
    first = {"calls": 2, "prompt_tokens": 10, "completion_tokens": 5, "latency_s": 1.0,
             "by_node": {"architect": 15}}
    second = {"calls": 1, "prompt_tokens": 4, "completion_tokens": 2, "latency_s": 0.5,
              "by_node": {"architect": 3, "writer": 3}}
    total = _add_usage(first, second)
    assert total["calls"] == 3 and total["prompt_tokens"] == 14
    assert total["by_node"] == {"architect": 18, "writer": 3}


class _FailingGraph:
    """Stands in for a compiled graph whose provider rejects the key."""

    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime

    async def astream(self, *_: Any, **__: Any):
        yield {
            "stage": "architect",
            "logs": [{"ts": "t", "node": "architect", "level": "warn",
                      "message": f"retrying with {self.runtime.settings.llm_key}"}],
        }
        raise RuntimeError(f"401 Incorrect API key provided: {self.runtime.settings.llm_key}")


async def test_keyed_run_uses_user_keys_and_stores_none_of_them(tmp_path: Path) -> None:
    settings = server_settings(tmp_path)
    store = MemoryStore(settings)
    await store.init()
    runtime = Runtime(
        settings=settings,
        llm=LLMGateway(settings),
        store=store,
        artifacts=ArtifactStore(settings.episodes_dir),
        tts=TTSTool(settings),
        sfx=SFXTool(settings),
        images=ImageTool(settings),
        video=VideoTool(settings),
    )
    seen: list[Runtime] = []

    def factory(keyed: Runtime) -> _FailingGraph:
        seen.append(keyed)
        return _FailingGraph(keyed)

    manager = RunManager(graph=None, runtime=runtime, graph_factory=factory)
    try:
        await store.create_episode(episode_id="ep-keys", title="Keys", brief={})
        keys = UserKeys.from_headers({key.lower(): value for key, value in HEADERS.items()})
        await manager._drive("ep-keys", {}, keys)

        assert seen and seen[0].settings.llm_key == LLM_SECRET
        assert seen[0].settings.elevenlabs_api_key == VOICE_SECRET
        assert seen[0].settings.fal_key is None  # the server's image key is not lent out
        assert runtime.settings.llm_key == "server-deepseek"  # shared runtime untouched

        row = await store.get_episode("ep-keys")
        assert row is not None and row["status"] == "failed"
        assert LLM_SECRET not in row["error"] and "[key hidden]" in row["error"]
    finally:
        await store.close()

    with sqlite3.connect(settings.db_path) as db:
        dump = "\n".join(db.iterdump())
    assert LLM_SECRET not in dump and VOICE_SECRET not in dump


# ------------------------------------------------------------ fallback mode
def _request(settings: Settings, headers: dict[str, str] | None = None) -> Any:
    return SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(runtime=SimpleNamespace(settings=settings))),
        headers={key.lower(): value for key, value in (headers or {}).items()},
    )


def test_fallback_is_the_default_mode(tmp_path: Path) -> None:
    assert Settings(_env_file=None, data_dir=tmp_path).resolved_key_mode == "fallback"
    assert Settings(_env_file=None, require_user_keys=False).resolved_key_mode == "server"
    assert Settings(_env_file=None, require_user_keys=True).resolved_key_mode == "user"


async def test_fallback_without_keys_uses_the_shared_server_keys(tmp_path: Path) -> None:
    settings = server_settings(tmp_path, require_user_keys=None, key_mode="fallback")
    assert await _user_keys(_request(settings)) is None  # nothing to merge: server keys as they are


async def test_fallback_refuses_only_when_the_server_has_no_key_either(tmp_path: Path) -> None:
    from fastapi import HTTPException

    bare = Settings(_env_file=None, data_dir=tmp_path, key_mode="fallback", demo_mode="auto")
    with pytest.raises(HTTPException) as caught:
        await _user_keys(_request(bare))
    assert caught.value.status_code == 401
    assert "no shared one" in caught.value.detail
    with pytest.raises(HTTPException):
        await _user_keys(_request(bare), tts=False)


async def test_fallback_mixes_user_and_server_keys_part_by_part(tmp_path: Path) -> None:
    settings = server_settings(tmp_path, require_user_keys=None, key_mode="fallback")
    only_llm = UserKeys(llm_base_url="https://llm.example/v1", llm_api_key=LLM_SECRET, llm_model="m")
    mixed = only_llm.apply(settings)
    assert mixed.llm_key == LLM_SECRET and mixed.llm_endpoint == "https://llm.example/v1"
    assert mixed.elevenlabs_api_key == "server-eleven" and mixed.fal_key == "server-fal"

    only_voice = UserKeys(elevenlabs_api_key=VOICE_SECRET).apply(settings)
    assert only_voice.llm_key == "server-deepseek"
    assert only_voice.elevenlabs_api_key == VOICE_SECRET
    assert only_voice.google_tts_api_key is None  # the user's narration, not a mix of engines

    keys = await _user_keys(_request(settings, {"X-ElevenLabs-API-Key": VOICE_SECRET}))
    assert keys is not None and keys.elevenlabs_api_key == VOICE_SECRET


async def test_saved_account_keys_are_used_without_headers(tmp_path: Path) -> None:
    from memory.store import MemoryStore

    settings = server_settings(tmp_path, require_user_keys=None, key_mode="user")
    store = MemoryStore(settings)
    await store.init()
    try:
        await store.save_user_keys(
            "u1",
            {
                "llm_base_url": "https://api.example.com/v1",
                "llm_api_key": "saved-llm-secret",
                "llm_model": "m",
                "elevenlabs_api_key": "saved-voice-secret",
            },
        )
        request = _request(settings, {"X-LLM-API-Key": "stale-header-key"})
        request.app.state.runtime.store = store
        request.state = SimpleNamespace(user={"id": "u1"})
        keys = await _user_keys(request)
        assert keys is not None and keys.llm_api_key == "saved-llm-secret"
        assert keys.elevenlabs_api_key == "saved-voice-secret"
    finally:
        await store.close()
