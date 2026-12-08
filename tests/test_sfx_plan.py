"""Deterministic SFX planning: cue parsing, anchoring and ambience."""

from __future__ import annotations

from tools.sfx_plan import build_plan, parse_script, stable_seed

SCRIPT = """# The Light

## COLD OPEN
[SCENE 1 — INT. LIGHTHOUSE — NIGHT]
(SFX: wind rattles the shutters)
NARRATOR: The light sweeps the water.
MARA: Did you hear that?

[SCENE 2 — EXT. CLIFF — DAWN]
(SFX: a gull cries once)
NARRATOR: Morning arrives.
"""

SEGMENTS = [
    {"id": 1, "text": "The light sweeps the water.", "start": 0.0, "end": 2.0},
    {"id": 2, "text": "Did you hear that?", "start": 2.2, "end": 4.0},
    {"id": 3, "text": "Morning arrives.", "start": 5.0, "end": 8.0},
]


def plan(**overrides):
    base = {
        "series_voice_signature": "rain under everything, a bell through water",
        "genre": "Gothic romance",
        "tone": "salt-bitten",
        "max_ambience_beds": 3,
    }
    base.update(overrides)
    return build_plan(SCRIPT, SEGMENTS, **base)


def test_parse_script_finds_cues_lines_and_scenes() -> None:
    parsed = parse_script(SCRIPT)
    assert len(parsed.cues) == 2
    assert len(parsed.lines) == 3
    assert parsed.total_words == 11
    assert [scene["index"] for scene in parsed.scenes] == [1, 2]
    assert parsed.cues[0].text == "wind rattles the shutters"
    assert parsed.cues[1].word_offset == 9
    assert parsed.lines[0].scene == 1
    assert parsed.lines[-1].scene == 2


def test_plan_anchors_cues_and_adds_beds() -> None:
    result = plan()
    one_shots = [cue for cue in result.cues if cue.kind == "one_shot"]
    beds = [cue for cue in result.cues if cue.kind == "ambience"]
    assert len(one_shots) == 2
    assert len(beds) == 2
    assert one_shots[0].start_s == 0.0
    assert 4.0 <= one_shots[1].start_s <= 4.7
    assert one_shots[0].prompt.startswith("TrackType: SFX.")
    assert "wind rattles" in one_shots[0].prompt
    assert beds[0].loop is True and beds[0].duck is True
    assert beds[0].gain_db == -26.0
    assert beds[0].start_s == 0.0
    assert beds[1].start_s >= 4.5


def test_plan_can_disable_ambience() -> None:
    result = plan(max_ambience_beds=0)
    assert result.cues
    assert all(cue.kind == "one_shot" for cue in result.cues)


def test_plan_caps_one_shots() -> None:
    result = plan(max_one_shots=1, max_ambience_beds=0)
    assert len(result.cues) == 1
    assert any("first 1" in note for note in result.notes)


def test_plan_falls_back_to_proportional_without_timings() -> None:
    result = build_plan(
        SCRIPT,
        [{"id": 1, "text": "Morning arrives.", "start": 0.0, "end": 2.0}],
        series_voice_signature="rain",
        max_ambience_beds=0,
    )
    assert result.cues
    assert any("proportionally" in note for note in result.notes)


def test_plan_without_narration_is_empty() -> None:
    result = build_plan(SCRIPT, [])
    assert result.cues == []
    assert result.episode_duration_s == 0.0
    assert result.notes


def test_feedback_reaches_prompts_and_seeds() -> None:
    result = plan(feedback="less rain, more room")
    assert all("Director note: less rain, more room" in cue.prompt for cue in result.cues)
    plain = plan()
    assert result.cues[0].seed != plain.cues[0].seed


def test_stable_seed_is_reproducible() -> None:
    assert stable_seed("rain", 4) == stable_seed("rain", 4)
    assert stable_seed("rain", 4) != stable_seed("rain", 5)
