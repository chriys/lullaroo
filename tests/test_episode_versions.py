"""One episode, one script, several languages."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from agents import script_translator
from agents.base import AgentContext
from agents.tts_utils import parse_script_lines
from api import routes
from core.config import Settings
from core.language import current_language
from core.llm import LLMError
from core.provider_errors import ProviderError
from graph.runner import RunManager
from graph.versions import VersionManager, reuse_assets
from memory.models import Character, CharacterBible, EpisodeBrief, LineDirections, SFXCue
from memory.store import MemoryStore
from tools.artifacts import ArtifactStore

SCRIPT = """# The Night Gate

## COLD OPEN
[SCENE 1 — EXT. GATE — NIGHT]
(SFX: iron gate creaks)
NARRATOR: The gate opened at midnight.
(quietly)
MARA: You came. (a breath) I was not sure.
Rain fell on the stones.
ELI: I always come.
"""
CAST = CharacterBible(
    characters=[
        Character(id="mara", name="Mara Voss", role="lead"),
        Character(id="eli", name="Eli Crane", role="co-lead"),
    ]
)


class FakeLLM:
    """Translates by prefixing; can skip keys or repeat the speaker's label."""

    def __init__(self) -> None:
        self.skip_once: set[str] = set()
        self.always_skip = False
        self.translations = 0

    async def generate_json(self, *, node: str, user: str, schema: Any, **_: Any) -> Any:
        if schema is LineDirections:
            return LineDirections(lines=[])
        assert node == "script_translator" and current_language() == "fr"
        self.translations += 1
        items = json.loads(user[user.rindex("\n{") :])["items"]
        skipped, self.skip_once = self.skip_once, set()
        return schema(
            items={
                key: f"MARA: fr {value}" if value.startswith("You came") else f"fr {value}"
                for key, value in items.items()
                if key not in skipped and not (self.always_skip and key != "0")
            }
        )


async def _translate(llm: FakeLLM) -> script_translator.TranslatedScript:
    ctx = AgentContext(settings=Settings(_env_file=None), llm=llm)  # type: ignore[arg-type]
    return await script_translator.run(
        ctx, script=SCRIPT, logline="A gate.", characters=CAST, target="fr"
    )


async def test_translated_script_keeps_every_line_and_speaker() -> None:
    result = await _translate(FakeLLM())
    assert (result.title, result.logline) == ("fr The Night Gate", "fr A gate.")
    before, after = parse_script_lines(SCRIPT), parse_script_lines(result.script)
    assert [line.speaker for line in after] == ["NARRATOR", "MARA", "NARRATOR", "ELI"]
    assert [line.text for line in after] == [f"fr {line.text}" for line in before]
    assert [line.hint for line in after] == [line.hint for line in before]
    # Scene markers and sound cues are the same, so the same sounds can be reused.
    assert "[SCENE 1 — EXT. GATE — NIGHT]" in result.script
    assert "(SFX: iron gate creaks)" in result.script


async def test_skipped_lines_are_asked_again_and_never_left_in_the_old_language() -> None:
    llm = FakeLLM()
    llm.skip_once = {"9"}
    assert "ELI: fr I always come." in (await _translate(llm)).script
    assert llm.translations == 2

    llm.always_skip = True
    with pytest.raises(LLMError, match="left out"):
        await _translate(llm)


def test_sounds_are_matched_by_scene_and_text() -> None:
    cue = SFXCue(id="one-01", prompt="p", scene=1, source_line="gate", start_s=9)
    unknown = SFXCue(id="one-02", prompt="p", scene=2, source_line="new")
    kept, assets = reuse_assets(
        [cue, unknown],
        [{"id": "one-07", "kind": "one_shot", "scene": 1, "source_line": "gate"}],
        [{"cue_id": "one-07", "kind": "one_shot", "path": "audio/sfx/one-07.wav"}],
    )
    assert kept == [cue]
    assert (assets[0].cue_id, assets[0].path) == ("one-01", "audio/sfx/one-07.wav")


class FakeTTS:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail: Exception | None = None

    async def synthesize(self, *, segments: Any, episode_dir: Path, **kwargs: Any) -> Any:
        self.calls.append({"texts": [item.text for item in segments], **kwargs})
        if self.fail:
            raise self.fail
        path = episode_dir / "audio" / "narration.mp3"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"mp3-fr")
        meta = [
            {"speaker": s.speaker, "text": s.text, "kind": s.kind, "start": i, "end": i + 1}
            for i, s in enumerate(segments)
        ]
        return SimpleNamespace(
            audio_path=path, narration_path=path, duration=12.0, segments=meta, note=""
        )


class Studio:
    def __init__(self, client: AsyncClient, manager: VersionManager, **parts: Any) -> None:
        self.client, self.manager = client, manager
        self.__dict__.update(parts)

    async def settled(self) -> None:
        for task in list(self.manager._tasks.values()):
            await task

    async def versions(self) -> list[dict[str, Any]]:
        return (await self.client.get("/api/episodes/ep-test01/versions")).json()["versions"]


async def _studio(tmp_path: Path, **overrides: Any) -> AsyncIterator[Studio]:
    options: dict[str, Any] = {
        "data_dir": tmp_path,
        "auth_enabled": False,
        "key_mode": "server",
        "llm_provider": "deepseek",
        "deepseek_api_key": "k",
        "demo_mode": "off",
        "tts_provider": "elevenlabs",
        "elevenlabs_api_key": "k",
        **overrides,
    }
    settings = Settings(_env_file=None, **options)
    store = MemoryStore(settings)
    await store.init()
    await store.create_episode(episode_id="ep-test01", title="The Night Gate", brief={})
    await store.update_episode("ep-test01", status="completed")
    brief = EpisodeBrief(formula="mystery", goal="open the gate", also_languages=["fr"])
    values = {
        "polished_script": SCRIPT,
        "series_bible": {"title": "Gates", "language": "en"},
        "character_bible": CAST.model_dump(),
        "selected_outline": {"logline": "A gate."},
        # A length from before today's minimum: old episodes still get versions.
        "brief": {**brief.model_dump(), "target_length_minutes": 1},
        "tts_provider": "elevenlabs",
        "status": "completed",
    }

    async def aget_state(_config: Any) -> Any:
        return SimpleNamespace(values=values, interrupts=[], next=())

    runtime = SimpleNamespace(
        settings=settings,
        store=store,
        llm=FakeLLM(),
        tts=FakeTTS(),
        artifacts=ArtifactStore(settings.episodes_dir),
    )
    runtime.with_keys = lambda _keys: runtime
    graph = SimpleNamespace(aget_state=aget_state)
    manager = VersionManager(graph, runtime)  # type: ignore[arg-type]
    app = FastAPI()
    app.include_router(routes.router)
    app.state.runtime, app.state.graph, app.state.versions = runtime, graph, manager
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://studio") as client:
        yield Studio(client, manager, store=store, runtime=runtime, values=values, graph=graph)
    await manager.shutdown()
    await store.close()


@pytest.fixture
async def studio(tmp_path: Path) -> AsyncIterator[Studio]:
    async for item in _studio(tmp_path):
        yield item


async def test_episode_gets_a_second_language(studio: Any) -> None:
    url = "/api/episodes/ep-test01/versions"
    assert (await studio.client.post(url, json={"language": "fr"})).status_code == 202
    again = await studio.client.post(url, json={"language": "fr"})
    assert again.status_code == 409 and "already being made" in again.json()["detail"]
    await studio.settled()

    [version] = await studio.versions()
    assert version["status"] == "ready", version["error"]
    assert (version["title"], version["duration"]) == ("fr The Night Gate", 12.0)
    assert not version["outdated"]
    call = studio.runtime.tts.calls[0]
    assert call["language"] == "fr" and "fr I always come." in call["texts"]
    # The transcript carries the script's lines, not the spoken names.
    assert [line["text"] for line in version["timeline"]][0] == "fr The gate opened at midnight."
    assert len(version["timeline"]) == 4
    assert (await studio.client.get(version["audio_url"])).content == b"mp3-fr"
    assert "MARA: (a breath) fr You came." in (await studio.client.get(version["script_url"])).text
    card = (await studio.client.get("/api/episodes")).json()["episodes"][0]
    assert card["also_in"] == ["fr"]

    studio.values["polished_script"] = SCRIPT + "MARA: One more line.\n"
    assert (await studio.versions())[0]["outdated"]


async def test_retry_after_a_voice_failure_does_not_translate_again(studio: Any) -> None:
    studio.runtime.tts.fail = ProviderError("Out of credit", provider="ElevenLabs", kind="credit")
    await studio.manager.start("ep-test01", "fr")
    await studio.settled()
    [failed] = await studio.versions()
    assert (failed["status"], failed["error"]) == ("failed", "Out of credit")
    assert failed["script_url"] and not failed["audio_url"]  # the text is readable already

    studio.runtime.tts.fail = None
    await studio.manager.start("ep-test01", "fr")
    await studio.settled()
    [ready] = await studio.versions()
    assert (ready["status"], ready["error"]) == ("ready", "")
    assert studio.runtime.llm.translations == 1


async def test_refusals(studio: Any) -> None:
    url = "/api/episodes/ep-test01/versions"
    same = await studio.client.post(url, json={"language": "en"})
    assert same.status_code == 409 and "already in English" in same.json()["detail"]
    missing = await studio.client.get(f"{url}/fr/audio")
    assert missing.status_code == 404
    await studio.store.update_episode("ep-test01", status="running")
    early = await studio.client.post(url, json={"language": "fr"})
    assert early.status_code == 409 and "Finish" in early.json()["detail"]


async def test_without_a_voice_key_the_script_is_still_translated(tmp_path: Path) -> None:
    async for studio in _studio(tmp_path, elevenlabs_api_key=None):
        await studio.manager.start("ep-test01", "fr")
        await studio.settled()
        [version] = await studio.versions()
        assert version["status"] == "ready" and "not voiced" in version["note"]
        assert version["audio_url"] is None and studio.runtime.tts.calls == []


async def test_versions_asked_in_the_brief_start_when_the_episode_ships(studio: Any) -> None:
    runs = RunManager(studio.graph, studio.runtime, on_completed=studio.manager.start_requested)
    studio.runtime.llm.usage_for = lambda _id: {}

    async def astream(*_: Any, **__: Any) -> AsyncIterator[dict[str, Any]]:
        yield studio.values

    studio.graph.astream = astream
    await runs._drive("ep-test01", None)
    await studio.settled()
    [version] = await studio.versions()
    assert (version["language"], version["status"]) == ("fr", "ready")

    # A rejected episode is not translated.
    studio.values["status"] = "rejected"
    calls = len(studio.runtime.tts.calls)
    await runs._drive("ep-test01", None)
    assert not studio.manager._tasks and len(studio.runtime.tts.calls) == calls


async def test_a_restart_leaves_no_version_stuck(studio: Any) -> None:
    await studio.store.save_episode_version("ep-test01", "fr", status="voicing")
    assert await studio.store.mark_stale_versions_failed() == 1
    [version] = await studio.versions()
    assert version["status"] == "failed" and "restarted" in version["error"]
