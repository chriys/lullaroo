"""The audio says exactly what the script says, and the narrator names who speaks."""

from __future__ import annotations

from typing import Any

import pytest

from agents import style_voice_adapter
from agents.base import AgentContext
from agents.tts_utils import announce_speakers, parse_script_lines, segments_from_lines
from core.config import Settings
from memory.models import Character, CharacterBible, EpisodeBrief, LineDirections, SeriesBible

SCRIPT = """# Pier Test

## COLD OPEN

[SCENE 1 — EXT. PIER — DUSK]

(SFX: Rain drumming on oilskin)

NARRATOR: High tide swallows the causeway in six minutes.

ELIAS THORNE: You are standing in my path, Mara.

MARA VOSS: Hand over the envelope.

MARA VOSS: (Breath hitching) My handwriting. But I never wrote this.

(whispered)
ÉLODIE: Ne te retourne pas.

NARRATOR: Mara turns anyway.

MARA VOSS: Who's there?

[SCENE 2 — INT. LIGHTHOUSE — NIGHT]

The lamp turns, slow as breath.
"""

CAST = CharacterBible(
    characters=[
        Character(id="mara", name="Mara Voss", role="lead"),
        Character(id="elias", name="Elias Thorne", role="rival"),
        Character(id="elodie", name="Élodie", role="witness"),
    ]
)


def test_every_spoken_line_is_kept_word_for_word() -> None:
    lines = parse_script_lines(SCRIPT)
    assert [(line.speaker, line.text) for line in lines] == [
        ("NARRATOR", "High tide swallows the causeway in six minutes."),
        ("ELIAS THORNE", "You are standing in my path, Mara."),
        ("MARA VOSS", "Hand over the envelope."),
        ("MARA VOSS", "My handwriting. But I never wrote this."),
        ("ÉLODIE", "Ne te retourne pas."),
        ("NARRATOR", "Mara turns anyway."),
        ("MARA VOSS", "Who's there?"),
        ("NARRATOR", "The lamp turns, slow as breath."),
    ]
    # Acting notes steer the delivery and are never read aloud.
    assert lines[3].hint == "Breath hitching"
    assert lines[4].hint == "whispered"
    assert lines[-1].scene_break and not lines[1].scene_break
    segments = segments_from_lines(lines)
    assert segments[-2].pause_after_ms == 1000  # before the new scene


def test_the_narrator_names_each_new_speaker_once() -> None:
    segments = announce_speakers(segments_from_lines(parse_script_lines(SCRIPT)), CAST)
    spoken = [(seg.kind, seg.speaker, seg.text) for seg in segments]
    assert spoken[:8] == [
        ("line", "NARRATOR", "High tide swallows the causeway in six minutes."),
        ("announce", "NARRATOR", "Elias."),
        ("line", "ELIAS THORNE", "You are standing in my path, Mara."),
        ("announce", "NARRATOR", "Mara."),
        ("line", "MARA VOSS", "Hand over the envelope."),
        ("line", "MARA VOSS", "My handwriting. But I never wrote this."),  # same speaker
        ("announce", "NARRATOR", "Élodie."),
        ("line", "ÉLODIE", "Ne te retourne pas."),
    ]
    # "Mara turns anyway." already names her: no second "Mara." right after.
    after = spoken[spoken.index(("line", "NARRATOR", "Mara turns anyway.")) + 1]
    assert after == ("line", "MARA VOSS", "Who's there?")
    assert [seg.id for seg in segments] == list(range(1, len(segments) + 1))


class _FakeLLM:
    def __init__(self, reply: Any) -> None:
        self.reply = reply
        self.prompts: list[str] = []

    async def generate_json(self, *, user: str, schema: Any, **_: Any) -> Any:
        self.prompts.append(user)
        if isinstance(self.reply, Exception):
            raise self.reply
        return schema.model_validate(self.reply)


@pytest.mark.parametrize("announce", [True, False])
async def test_adapter_directs_delivery_but_never_rewrites(announce: bool) -> None:
    llm = _FakeLLM(
        {
            "lines": [
                {"n": 2, "direction": "cold, steady", "pause_after_ms": 400},
                # A model that tries to rewrite text has nowhere to put it.
                {"n": 3, "direction": "firm", "text": "Give me that NOW."},
            ]
        }
    )
    settings = Settings(_env_file=None, demo_mode="off", llm_api_key="x", llm_base_url="http://x", llm_model="m")
    brief = EpisodeBrief(formula="f", goal="g", announce_speakers=announce)
    tts = await style_voice_adapter.run(
        AgentContext(settings=settings, llm=llm),  # type: ignore[arg-type]
        brief=brief,
        series=SeriesBible(),
        characters=CAST,
        script=SCRIPT,
        provider="elevenlabs",
    )
    lines = [seg for seg in tts.segments if seg.kind == "line"]
    assert [seg.text for seg in lines] == [line.text for line in parse_script_lines(SCRIPT)]
    assert lines[1].direction == "cold, steady" and lines[1].pause_after_ms == 400
    assert lines[3].direction == "Breath hitching"  # the writer's note when none is given
    assert any(seg.kind == "announce" for seg in tts.segments) is announce
    assert "12." not in llm.prompts[0] and "8. NARRATOR: The lamp turns" in llm.prompts[0]


async def test_adapter_still_renders_the_script_when_direction_fails() -> None:
    from core.llm import LLMError

    settings = Settings(_env_file=None, demo_mode="off", llm_api_key="x", llm_base_url="http://x", llm_model="m")
    tts = await style_voice_adapter.run(
        AgentContext(settings=settings, llm=_FakeLLM(LLMError("bad json"))),  # type: ignore[arg-type]
        brief=EpisodeBrief(formula="f", goal="g"),
        series=SeriesBible(),
        characters=CAST,
        script=SCRIPT,
        provider="elevenlabs",
    )
    assert len([seg for seg in tts.segments if seg.kind == "line"]) == 8


def test_line_directions_schema_ignores_extra_text() -> None:
    parsed = LineDirections.model_validate({"lines": [{"n": 1, "text": "rewritten"}]})
    assert not hasattr(parsed.lines[0], "text")
