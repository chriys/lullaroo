"""A speaker's name is never read aloud, whatever the script's layout."""

from __future__ import annotations

from agents.tts_utils import parse_script_lines
from core.script_format import one_line_speeches
from tools.sfx_plan import parse_script


def _heard(script: str) -> list[tuple[str, str, str]]:
    return [(line.speaker, line.text, line.hint) for line in parse_script_lines(script)]


def test_name_above_the_speech() -> None:
    script = """[SCENE 1 — PIER — DUSK]
NARRATOR:
The tide is rising.

(SFX: rain)
MARA VOSS:
Take your hand out.
(beat)
Slowly.

Rain fell on the pier.

ÉLISE THORNE:

(Voice flat)
You are in the way.
"""
    assert _heard(script) == [
        ("NARRATOR", "The tide is rising.", ""),
        ("MARA VOSS", "Take your hand out.", ""),
        ("MARA VOSS", "Slowly.", "beat"),
        ("NARRATOR", "Rain fell on the pier.", ""),
        ("ÉLISE THORNE", "You are in the way.", "Voice flat"),
    ]


def test_bold_labels_notes_and_bare_cues() -> None:
    script = """**MARA:** One.
**ELI**: Two.
MARA (whispering): Three.
**ELI (V.O.):**
Four.
SFX: thunder
"""
    assert _heard(script) == [
        ("MARA", "One.", ""),
        ("ELI", "Two.", ""),
        ("MARA", "Three.", "whispering"),
        ("ELI", "Four.", "V.O."),
    ]


def test_single_line_scripts_are_untouched() -> None:
    script = "# T\n\n[SCENE 1]\n(SFX: wind)\nMARA: You came. (a breath) Late: again.\nRain fell."
    assert one_line_speeches(script) == script


def test_a_name_cut_off_by_a_new_scene_says_nothing() -> None:
    assert _heard("MARA:\n[SCENE 2]\nThe door opens.") == [("NARRATOR", "The door opens.", "")]


def test_sound_cues_are_timed_without_counting_names() -> None:
    parsed = parse_script("[SCENE 1]\nMARA VOSS:\nOne two.\n\n(SFX: rain)\n")
    assert [line.speaker for line in parsed.lines] == ["MARA VOSS"]
    assert parsed.cues[0].word_offset == 2
