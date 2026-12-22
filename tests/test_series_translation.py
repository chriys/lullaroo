"""Translate a series into a new copy: text changes, structure and names never do."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agents import series_translator
from api import routes
from core.config import Settings
from core.language import current_language
from memory.models import Character, CharacterBible, SeriesBible
from memory.store import MemoryStore


def _bibles() -> tuple[SeriesBible, CharacterBible]:
    bible = SeriesBible(
        title="The Night Gate",
        logline="A gate opens once a night.",
        season_question="Who locked it?",
        tropes=["slow burn", "locked room"],
        continuity_ledger=["Ep 1: Mara finds the key."],
        visual_signature="sodium-orange, 35mm grain",
        narrator_voices={"elevenlabs": "21m00Tcm4TlvDq8ikWAM"},
        rating="PG-13",
    )
    characters = CharacterBible(
        characters=[
            Character(
                id="mara-voss",
                name="Mara Voss",
                role="lead",
                desire="To open the gate.",
                relationships={"eli-crane": "She trusts him too fast."},
                history=["Ep 1: finds the key."],
                visual_prompt="woman, 28, raincoat",
            ),
            Character(id="eli-crane", name="Eli Crane", role="co-lead", fear="Being seen."),
        ],
        dynamics=["Mara and Eli circle each other."],
    )
    return bible, characters


def test_flatten_and_apply_put_every_string_back_in_place() -> None:
    bible, characters = _bibles()
    items = series_translator.flatten(bible, characters)
    assert items["b.title"] == "The Night Gate"
    assert items["c.0.rel.eli-crane"] == "She trusts him too fast."
    assert "b.visual_signature" not in items  # image prompts stay in English
    assert not any(key.endswith(".name") or key.endswith(".id") for key in items)

    translated = {key: f"FR {value}" for key, value in items.items()}
    del translated["b.logline"]  # a string the model skipped keeps its original text
    new_bible, new_cast = series_translator.apply(bible, characters, translated)
    assert new_bible.title == "FR The Night Gate"
    assert new_bible.logline == "A gate opens once a night."
    assert new_bible.tropes == ["FR slow burn", "FR locked room"]
    assert new_bible.visual_signature == bible.visual_signature
    assert new_bible.narrator_voices == bible.narrator_voices
    mara = new_cast.characters[0]
    assert (mara.id, mara.name, mara.visual_prompt) == (
        "mara-voss",
        "Mara Voss",
        "woman, 28, raincoat",
    )
    assert mara.relationships == {"eli-crane": "FR She trusts him too fast."}
    assert new_cast.dynamics == ["FR Mara and Eli circle each other."]
    assert bible.title == "The Night Gate"  # the original is not touched


def test_chunks_keep_order_and_stay_small() -> None:
    items = {f"k{i}": "x" * 900 for i in range(12)}
    groups = series_translator.chunks(items, limit=2000)
    assert len(groups) > 1
    assert [key for group in groups for key in group] == list(items)
    assert all(sum(len(value) for value in group.values()) <= 2000 for group in groups)


class FakeLLM:
    def __init__(self) -> None:
        self.languages: list[str] = []

    async def generate_json(self, *, user: str, schema: Any, **_: Any) -> Any:
        self.languages.append(current_language())
        payload = json.loads(user[user.rindex("\n\n{") :])
        return schema(items={key: f"[fr] {value}" for key, value in payload["items"].items()})


@pytest.fixture
async def studio(tmp_path: Path) -> AsyncIterator[tuple[TestClient, FakeLLM, MemoryStore]]:
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path,
        auth_enabled=False,
        key_mode="server",
        llm_provider="deepseek",
        deepseek_api_key="server-key",
        demo_mode="off",
    )
    store = MemoryStore(settings)
    await store.init()
    llm = FakeLLM()
    runtime = SimpleNamespace(settings=settings, store=store, llm=llm)
    runtime.with_keys = lambda _keys: runtime
    app = FastAPI()
    app.include_router(routes.router)
    app.state.runtime = runtime
    try:
        yield TestClient(app), llm, store
    finally:
        await store.close()


async def test_translate_creates_a_new_series_and_leaves_the_original(studio: Any) -> None:
    client, llm, store = studio
    bible, characters = _bibles()
    original = await store.create_series(bible=bible, characters=characters)

    response = client.post(f"/api/series/{original['id']}/translate", json={"language": "fr"})
    assert response.status_code == 201, response.text
    card = response.json()["series"]
    assert card["id"] != original["id"]
    assert card["language"] == "fr" and card["translated_from"] == original["id"]
    assert card["title"] == "[fr] The Night Gate"
    assert card["narrator_voices"] == {"elevenlabs": "21m00Tcm4TlvDq8ikWAM"}
    assert set(llm.languages) == {"fr"}  # the French directive was on for every call

    cast = await store.get_character_bible(card["id"])
    assert [c.name for c in cast.characters] == ["Mara Voss", "Eli Crane"]
    assert cast.characters[0].desire == "[fr] To open the gate."
    kept = await store.get_series_bible(original["id"])
    assert (kept.title, kept.language) == ("The Night Gate", "en")

    same = client.post(f"/api/series/{original['id']}/translate", json={"language": "en"})
    assert same.status_code == 400 and "already in English" in same.json()["detail"]
