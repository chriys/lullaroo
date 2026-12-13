"""Automatic pronunciation suggestions: proposed by the scout, decided by the director."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from agents import pronunciation_scout
from agents.base import AgentContext
from core.config import Settings
from memory.models import CharacterBible, PronunciationSuggestion, SeriesBible
from memory.store import DEFAULT_SERIES_ID, MemoryStore

SCRIPT = "MARA: Siobhan left at dawn.\nELIAS: Then Thorne lied to us.\nNARRATOR: The tide rose."


def suggestion(term: str, say_as: str) -> PronunciationSuggestion:
    return PronunciationSuggestion(term=term, say_as=say_as, reason="unusual spelling")


def test_scout_keeps_only_new_respelled_words_from_the_script() -> None:
    kept = pronunciation_scout.keep(
        [
            suggestion("Siobhan", "SHIV-awn"),
            suggestion("siobhan", "SHIV-awn"),  # duplicate
            suggestion("Thorne", "THORN"),  # already handled
            suggestion("Galway", "GAWL-way"),  # not in the script
            suggestion("tide", "tide"),  # not respelled
            suggestion("", "x"),
        ],
        SCRIPT,
        skip={"thorne"},
    )
    assert [(item.term, item.say_as) for item in kept] == [("Siobhan", "SHIV-awn")]


def test_scout_caps_suggestions() -> None:
    words = [f"Name{index}" for index in range(20)]
    kept = pronunciation_scout.keep(
        [suggestion(word, f"NAYM-{index}") for index, word in enumerate(words)],
        " ".join(words),
        skip=set(),
    )
    assert len(kept) == pronunciation_scout.MAX_SUGGESTIONS


async def test_demo_mode_suggests_nothing() -> None:
    settings = Settings(demo_mode="on")
    ctx = AgentContext(settings=settings, llm=None)  # type: ignore[arg-type]
    result = await pronunciation_scout.run(
        ctx, series=SeriesBible(), characters=CharacterBible(), script=SCRIPT, skip=set()
    )
    assert result == []


@pytest.mark.asyncio
async def test_suggestions_wait_for_the_director(tmp_path: Path) -> None:
    store = MemoryStore(Settings(data_dir=tmp_path, demo_mode="on"))
    await store.init()
    try:
        series = DEFAULT_SERIES_ID
        await store.save_pronunciation(series, "Thorne", "Thorn")
        await store.set_pronunciation_lock(series, "Thorne", True)

        added = await store.add_pronunciation_suggestions(
            series,
            [
                ("Siobhan", "SHIV-awn", "Irish spelling"),
                ("Thorne", "TORN", "would override a locked entry"),
                ("Aoife", "EE-fa", "Irish spelling"),
                ("Aoife", "AY-fa", "duplicate in one batch"),
            ],
        )
        assert [(entry.term, entry.source) for entry in added] == [
            ("Siobhan", "suggested"),
            ("Aoife", "suggested"),
        ]
        # The locked entry is untouched, and suggestions are not spoken yet.
        assert (await store.get_pronunciation(series, "Thorne")).say_as == "Thorn"  # type: ignore[union-attr]
        assert await store.pronunciation_map(series) == {"Thorne": "Thorn"}

        # Accepting makes it spoken; locking a suggestion also accepts it.
        accepted = await store.accept_pronunciation(series, "siobhan")
        assert accepted is not None and accepted.source == "director"
        locked = await store.set_pronunciation_lock(series, "Aoife", True)
        assert locked is not None and locked.source == "director" and locked.locked
        assert await store.pronunciation_map(series) == {
            "Aoife": "EE-fa",
            "Siobhan": "SHIV-awn",
            "Thorne": "Thorn",
        }

        # A removed word is never suggested again — until the director adds it back.
        await store.add_pronunciation_suggestions(series, [("Niamh", "NEEV", "")])
        assert await store.delete_pronunciation(series, "Niamh")
        assert await store.add_pronunciation_suggestions(series, [("Niamh", "NEEV", "")]) == []
        assert "niamh" in await store.pronunciation_skip_keys(series)
        await store.save_pronunciation(series, "Niamh", "NEEV")
        assert "Niamh" in await store.pronunciation_map(series)
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_existing_lexicons_are_migrated_as_director_entries(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, demo_mode="on")
    settings.ensure_dirs()
    with sqlite3.connect(settings.db_path) as conn:
        conn.execute(
            "CREATE TABLE pronunciations (series_id TEXT NOT NULL, term_key TEXT NOT NULL, "
            "term TEXT NOT NULL, say_as TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', "
            "locked INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL, "
            "PRIMARY KEY (series_id, term_key))"
        )
        conn.execute(
            "INSERT INTO pronunciations VALUES (?, 'thorne', 'Thorne', 'Thorn', '', 1, 'now')",
            (DEFAULT_SERIES_ID,),
        )
    store = MemoryStore(settings)
    await store.init()
    try:
        entry = await store.get_pronunciation(DEFAULT_SERIES_ID, "Thorne")
        assert entry is not None and entry.source == "director" and entry.locked
        assert await store.pronunciation_map(DEFAULT_SERIES_ID) == {"Thorne": "Thorn"}
    finally:
        await store.close()
