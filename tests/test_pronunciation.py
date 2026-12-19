"""Pronunciation lexicon: respellings applied at render time, frozen once locked."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.config import Settings
from core.pronunciation import apply_pronunciations, term_key
from memory.models import TTSSegment
from memory.store import DEFAULT_SERIES_ID, MemoryStore, PronunciationLocked
from tools.ffmpeg import write_silence
from tools.tts import TTSTool


def test_whole_words_any_case_and_possessives() -> None:
    lexicon = {"Thorne": "Thorn", "Siobhan": "Shiv-awn"}
    text, count = apply_pronunciations(
        "THORNE met Siobhan. Siobhan's letter, thorne's lie, Thornes and Thornebury.", lexicon
    )
    assert text == "Thorn met Shiv-awn. Shiv-awn's letter, Thorn's lie, Thornes and Thornebury."
    assert count == 4


def test_longest_term_wins_and_multiword_terms_match_any_spacing() -> None:
    lexicon = {"Mara": "MAR-uh", "Mara Voss": "MAR-uh Foss"}
    text, count = apply_pronunciations("Mara  Voss called. Mara waited.", lexicon)
    assert text == "MAR-uh Foss called. MAR-uh waited."
    assert count == 2


def test_empty_lexicon_or_text_is_untouched() -> None:
    assert apply_pronunciations("Plain line.", {}) == ("Plain line.", 0)
    assert apply_pronunciations("", {"a": "b"}) == ("", 0)
    assert term_key("  Mara   VOSS ") == "mara voss"


@pytest.mark.asyncio
async def test_locked_entries_never_change(tmp_path: Path) -> None:
    store = MemoryStore(Settings(data_dir=tmp_path, demo_mode="on"))
    await store.init()
    try:
        series = DEFAULT_SERIES_ID
        await store.save_pronunciation(series, "Thorne", "Thorny")
        fixed = await store.save_pronunciation(series, "thorne", "Thorn", "rhymes with born")
        # Same word in another case updates the entry and keeps the first spelling.
        assert (fixed.term, fixed.say_as, fixed.locked) == ("Thorne", "Thorn", False)
        assert len(await store.list_pronunciations(series)) == 1

        locked = await store.set_pronunciation_lock(series, "THORNE", True)
        assert locked is not None and locked.locked
        with pytest.raises(PronunciationLocked):
            await store.save_pronunciation(series, "Thorne", "Torn")
        with pytest.raises(PronunciationLocked):
            await store.delete_pronunciation(series, "Thorne")
        assert await store.pronunciation_map(series) == {"Thorne": "Thorn"}

        # Changing it again takes an explicit unlock.
        await store.set_pronunciation_lock(series, "Thorne", False)
        assert (await store.save_pronunciation(series, "Thorne", "Torn")).say_as == "Torn"
        assert await store.delete_pronunciation(series, "Thorne") is True
        assert await store.delete_pronunciation(series, "Thorne") is False
        assert await store.set_pronunciation_lock(series, "missing", True) is None
        with pytest.raises(ValueError):
            await store.save_pronunciation(series, "  ", "x")
        # Lexicons are per series.
        await store.save_pronunciation(series, "Voss", "Foss")
        assert await store.pronunciation_map("other-series") == {}
    finally:
        await store.close()


async def test_renderer_speaks_respellings_but_keeps_the_transcript(tmp_path: Path) -> None:
    tool = TTSTool(Settings(elevenlabs_api_key="test", data_dir=tmp_path))
    spoken: list[str] = []

    async def fake_speak(provider, text, voice, out_path, direction, style=None, **_context) -> None:
        spoken.append(text)
        await write_silence(out_path, 0.3, sample_rate=24000)

    tool._speak = fake_speak  # type: ignore[method-assign]
    segments = [
        TTSSegment(speaker="MARA", voice="v", text="Thorne, give me the letter."),
        TTSSegment(speaker="NARRATOR", voice="v", text="The tide rose."),
    ]
    result = await tool.synthesize(
        title="t",
        segments=segments,
        episode_dir=tmp_path / "ep",
        provider="elevenlabs",
        pronunciations={"Thorne": "Thorn"},
    )
    assert spoken == ["Thorn, give me the letter.", "The tide rose."]
    assert result.pronounced == 1
    # The script and the transcript keep the real spelling.
    assert segments[0].text == "Thorne, give me the letter."
    assert result.segments[0]["text"] == "Thorne, give me the letter."


async def test_preview_tries_a_candidate_respelling(tmp_path: Path) -> None:
    tool = TTSTool(Settings(elevenlabs_api_key="test"))
    sent: list[str] = []

    async def fake_speak(provider, text, voice, out_path, direction, style=None, **_context) -> None:
        sent.append(text)
        out_path.write_bytes(b"mp3")

    tool._speak = fake_speak  # type: ignore[method-assign]
    spoken = await tool.preview(
        text="Elias Thorne stayed.",
        out_path=tmp_path / "p.mp3",
        provider="elevenlabs",
        pronunciations={"Thorne": "Thorn"},
    )
    assert spoken == sent[0] == "Elias Thorn stayed."
    assert (tmp_path / "p.mp3").read_bytes() == b"mp3"
