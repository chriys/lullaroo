"""Immersive audio novel: the narrator carries the episode, and it is checked."""

from __future__ import annotations

from typing import Any

import pytest

from agents import engagement_optimizer, episode_plotter, quality_critic, script_writer
from agents.base import AgentContext
from agents.storytelling import narrator_share
from api.schemas import CreateEpisodeRequest
from core.config import Settings
from core.utils import word_count
from memory.models import (
    CharacterBible,
    ContinuityIssue,
    ContinuityReport,
    EpisodeBrief,
    Outline,
    OutlineBeat,
    SeriesBible,
)

THIN_SCENE = "NARRATOR: Rain fell.\nMARA: You came back here tonight.\nELI: I had to see you.\n"
RICH_SCENE = (
    "NARRATOR: Rain ran down the glass while Mara counted her own breaths, one hand flat "
    "on the cold sill.\nMARA: You came back.\nNARRATOR: Eli did not move. Water dripped from "
    "his sleeve onto the boards between them.\nELI: I had to.\n"
)
# About 450 words, the target of the three-minute brief below.
THIN = "# T\n" + THIN_SCENE * 30
RICH = "# T\n" + RICH_SCENE * 11
OUTLINE = Outline(
    title="T",
    logline="l",
    hook="h",
    cold_open="c",
    beats=[OutlineBeat(index=i, title="b", summary="s") for i in range(3)],
    cliffhanger="x",
)


class FakeLLM:
    def __init__(self, *texts: str) -> None:
        self.texts = list(texts)
        self.prompts: list[str] = []

    async def generate_text(self, *, user: str, **_: Any) -> str:
        self.prompts.append(user)
        return self.texts.pop(0)

    async def generate_json(self, *, user: str, **_: Any) -> Any:
        self.prompts.append(user)
        return None


def _ctx(llm: FakeLLM) -> AgentContext:
    settings = Settings(_env_file=None, deepseek_api_key="k", demo_mode="off")
    return AgentContext(settings=settings, llm=llm)  # type: ignore[arg-type]


def _brief(**changes: Any) -> EpisodeBrief:
    return EpisodeBrief(formula="mystery", goal="open the gate", target_length_minutes=3, **changes)


async def _write(llm: FakeLLM, brief: EpisodeBrief) -> str:
    return await script_writer.run(
        _ctx(llm),
        brief=brief,
        series=SeriesBible(),
        characters=CharacterBible(),
        outline=OUTLINE,
    )


async def _polish(llm: FakeLLM, brief: EpisodeBrief, script: str) -> str:
    return await engagement_optimizer.run(
        _ctx(llm),
        brief=brief,
        outline=OUTLINE,
        script=script,
        continuity=ContinuityReport(passed=True),
    )


def test_share_counts_only_words_that_are_heard() -> None:
    assert narrator_share("[SCENE 1]\n(SFX: rain)\nNARRATOR: One two three.\nMARA: Four.") == 0.75
    assert narrator_share("# Only a title") == 0


def test_words_are_counted_in_french_too() -> None:
    assert word_count("L’élève était à l'école, déjà.") == 5
    assert word_count("I don't know 12 of them") == 6


def test_immersive_is_the_default_and_can_be_declined() -> None:
    fields = {"series_id": "salt", "formula": "mystery", "goal": "open the gate", "tone": "dark"}
    assert CreateEpisodeRequest(**fields).storytelling == "immersive"
    assert CreateEpisodeRequest(**fields, storytelling="cinema").storytelling == "cinema"
    assert _brief().storytelling == "immersive"


async def test_a_thin_draft_is_deepened_once() -> None:
    llm = FakeLLM(THIN, RICH)
    assert await _write(llm, _brief()) == RICH
    assert "IMMERSIVE AUDIO NOVEL" in llm.prompts[0] and "use sparingly" not in llm.prompts[0]
    assert "{narrator}" not in "".join(llm.prompts)
    assert "the narrator speaks 17% of" in llm.prompts[1]


async def test_a_rushed_draft_is_deepened_to_the_length_asked_for() -> None:
    rushed = "# T\n" + RICH_SCENE * 5
    llm = FakeLLM(rushed, RICH)
    assert await _write(llm, _brief()) == RICH
    assert "for a target of 450" in llm.prompts[1]


@pytest.mark.parametrize("answer", [THIN, "# T\nNARRATOR: Rain."])
async def test_a_failed_deepening_never_replaces_the_draft(answer: str) -> None:
    assert await _write(FakeLLM(THIN, answer), _brief()) == THIN


async def test_cinema_keeps_the_dialogue_led_style() -> None:
    llm = FakeLLM(THIN)
    assert await _write(llm, _brief(storytelling="cinema")) == THIN
    assert "use sparingly" in llm.prompts[0] and "IMMERSIVE" not in llm.prompts[0]
    await _polish(FakeLLM(THIN), _brief(storytelling="cinema"), THIN)


async def test_the_polish_cannot_strip_the_narration() -> None:
    llm = FakeLLM(THIN)
    assert await _polish(llm, _brief(), RICH) == RICH
    assert "never thin them out" in llm.prompts[0]
    # In audio cinema the same edit is accepted.
    assert await _polish(FakeLLM(THIN), _brief(storytelling="cinema"), RICH) == THIN


async def test_the_polish_cannot_shorten_an_immersive_episode() -> None:
    shorter = "# T\n" + RICH_SCENE * 9
    assert await _polish(FakeLLM(shorter, shorter), _brief(), RICH) == RICH
    assert await _polish(FakeLLM(shorter), _brief(storytelling="cinema"), RICH) == shorter


async def test_a_shorter_polish_is_kept_when_it_repairs_the_story() -> None:
    shorter = "# T\n" + RICH_SCENE * 9
    broken = ContinuityReport(
        passed=False,
        issues=[ContinuityIssue(severity="high", where="scene 1", issue="Eli is dead", fix="cut")],
    )
    polished = await engagement_optimizer.run(
        _ctx(FakeLLM(shorter, "# T\nNARRATOR: Cut off.")),
        brief=_brief(),
        outline=OUTLINE,
        script=RICH,
        continuity=broken,
    )
    assert polished == shorter


async def test_plotter_and_critic_know_the_style() -> None:
    llm = FakeLLM()
    common = {"brief": _brief(), "series": SeriesBible()}
    await quality_critic.run(_ctx(llm), **common, outline=OUTLINE, script=RICH)
    share = f"{narrator_share(RICH):.0%}"
    assert share in llm.prompts[0] and "immersive audio novel" in llm.prompts[0]
    await episode_plotter.run(
        _ctx(llm),
        **common,
        characters=CharacterBible(),
        history=[],
        iteration=1,
        feedback="",
        count=1,
    )
    assert "4–6 beats" in llm.prompts[1]
