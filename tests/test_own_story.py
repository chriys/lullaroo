"""A story the director wrote: kept as told, from the wizard to every writer."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from agents import concept_strategist, own_story, series_architect, series_translator
from agents.base import AgentContext, series_block
from api import routes
from core.config import Settings
from core.language import current_language
from graph.nodes import _preserve_series_metadata
from memory.models import CharacterBible, EpisodeBrief, SeriesBible, StoryPerson, StoryPlan
from memory.store import MemoryStore
from tools.artifacts import ArtifactStore

STORY = (
    "The summer I turned twelve, my grandfather Jean took me to the lighthouse.\n\n"
    "He never said why. We ate sardines on the steps. The lamp was already dead.\n"
    "He died in October, and I kept the key."
)


def _plan(episodes: int, **changes: Any) -> StoryPlan:
    fields: dict[str, Any] = {
        "title": "The Key",
        "logline": "A child keeps the key of a dead lighthouse.",
        "premise": "One summer, one grandfather.",
        "genre": "Memoir",
        "tone": "Tender",
        "season_question": "Why the lighthouse?",
        "episodes": [f"Part {number + 1}" for number in range(episodes)],
        "facts": ["Jean dies in October."],
        "people": [StoryPerson(name="Jean", role="grandfather", portrait="A quiet man")],
        **changes,
    }
    return StoryPlan(**fields)


class FakeLLM:
    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.prompts: list[str] = []
        self.languages: list[str] = []

    async def generate_json(self, *, user: str, **_: Any) -> Any:
        self.prompts.append(user)
        self.languages.append(current_language())
        return self.answers.pop(0)


def _ctx(llm: Any) -> AgentContext:
    settings = Settings(_env_file=None, deepseek_api_key="k", demo_mode="off")
    return AgentContext(settings=settings, llm=llm)


async def _shape(llm: FakeLLM, **changes: Any) -> Any:
    options: dict[str, Any] = {
        "story": STORY,
        "title": "",
        "audience": "Everyone",
        "platform": "Podcast",
        "target_length_minutes": 10,
        "season_length": 2,
        "notes": "",
        **changes,
    }
    return await own_story.run(_ctx(llm), **options)


async def test_the_story_is_carried_into_the_bibles_without_inventions() -> None:
    llm = FakeLLM(_plan(2))
    concept = await _shape(llm, title="My lighthouse")
    assert STORY in llm.prompts[0] and "exactly 2 entries" in llm.prompts[0]
    assert (concept.title, concept.engine_id, concept.scores) == (
        "My lighthouse",
        "own-story",
        None,
    )

    bible = concept_strategist.concept_to_bible(concept)
    assert bible.source_story == STORY and bible.season_arc == ["Part 1", "Part 2"]
    [jean] = concept_strategist.concept_to_characters(concept).characters
    # One character is enough, and what the story does not say stays empty.
    assert (jean.name, jean.fear, jean.secret, jean.speech_patterns) == ("Jean", "", "", "")


async def test_a_wrong_split_is_asked_again_then_accepted_as_it_is() -> None:
    llm = FakeLLM(_plan(3), _plan(2))
    assert (await _shape(llm)).season_length == 2
    assert "Return exactly 2" in llm.prompts[1]
    assert (await _shape(FakeLLM(_plan(3), _plan(3)))).season_length == 3


def test_writers_get_the_story_with_its_rules_and_others_do_not() -> None:
    bible = SeriesBible(title="The Key", source_story=STORY)
    writers = series_block(bible)
    assert writers.count("He died in October") == 1 and "exactly as told" in writers
    assert "sardines" not in series_block(bible, with_story=False)
    assert "DIRECTOR'S OWN STORY" not in series_block(SeriesBible(title="Invented"))


async def test_the_architect_cannot_drop_the_directors_choices() -> None:
    current = SeriesBible(
        title="The Key",
        source_story=STORY,
        season_arc=["Part 1"],
        season_length=1,
        narrator_voices={"elevenlabs": "abc"},
        also_languages=["fr"],
    )
    rewritten = SeriesBible(title="The Key", season_arc=["A twist"], season_length=8)
    llm = FakeLLM(rewritten)
    answer = await series_architect.run(
        _ctx(llm),
        brief=EpisodeBrief(formula="memoir", goal="tell part 1"),
        bible=current,
        history=[],
    )
    kept = _preserve_series_metadata(answer, current)
    assert kept.source_story == STORY
    assert (kept.season_arc, kept.season_length) == (["Part 1"], 1)
    assert (kept.narrator_voices, kept.also_languages) == ({"elevenlabs": "abc"}, ["fr"])

    # An invented series may still grow its arc.
    invented = _preserve_series_metadata(
        SeriesBible(title="Invented", season_arc=["A twist"]), SeriesBible(title="Invented")
    )
    assert invented.season_arc == ["A twist"]


def test_the_story_is_translated_with_the_series() -> None:
    bible = SeriesBible(title="The Key", source_story=STORY)
    items = series_translator.flatten(bible, CharacterBible())
    translated, _ = series_translator.apply(
        bible, CharacterBible(), {key: f"fr {value}" for key, value in items.items()}
    )
    lines = translated.source_story.split("\n")
    assert len(lines) == 4 and lines[1] == ""  # paragraphs stay paragraphs
    assert lines[3] == "fr He died in October, and I kept the key."


@pytest.fixture
async def client(tmp_path: Path) -> AsyncIterator[tuple[AsyncClient, Any]]:
    settings = Settings(
        _env_file=None, data_dir=tmp_path, auth_enabled=False, key_mode="server", demo_mode="on"
    )
    store = MemoryStore(settings)
    await store.init()
    runtime = SimpleNamespace(
        settings=settings, store=store, llm=None, artifacts=ArtifactStore(settings.episodes_dir)
    )
    runtime.with_keys = lambda _keys: runtime
    app = FastAPI()
    app.include_router(routes.router)
    app.state.runtime = runtime
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://studio") as http:
        yield http, runtime
    await store.close()


async def test_from_the_wizard_to_a_series(client: Any) -> None:
    http, runtime = client
    short = await http.post("/api/series/own-story", json={"story": "Too short."})
    assert short.status_code == 422

    # Without a writing model the story is cut into parts, word for word.
    body = {"story": STORY, "language": "fr", "season_length": 2}
    concept = (await http.post("/api/series/own-story", json=body)).json()["concept"]
    assert concept["language"] == "fr" and len(concept["season_arc"]) == 2
    assert "I kept the key" in concept["season_arc"][-1]

    created = await http.post("/api/series", json={"concept": concept})
    assert created.status_code == 201, created.text
    card = created.json()["series"]
    assert (card["engine_name"], card["season_length"]) == ("Own story", 2)
    assert (await runtime.store.get_series_bible(card["id"])).source_story == STORY
