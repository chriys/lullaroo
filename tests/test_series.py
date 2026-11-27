"""Series scoping and migration contracts."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from core.config import Settings
from memory.models import CharacterBible, SeriesBible
from memory.store import DEFAULT_SERIES_ID, MemoryStore


@pytest.mark.asyncio
async def test_seeded_series_is_self_contained(tmp_path: Path) -> None:
    store = MemoryStore(Settings(data_dir=tmp_path, demo_mode="on"))
    await store.init()
    try:
        series = await store.list_series()
        assert [item["id"] for item in series] == [DEFAULT_SERIES_ID]
        assert series[0]["bible"]["title"] == "The Salt House"

        bible = await store.get_series_bible(DEFAULT_SERIES_ID)
        characters = await store.get_character_bible(DEFAULT_SERIES_ID)
        assert bible.engine_id == "gothic-haunting"
        assert len(characters.characters) >= 2
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_series_canon_and_episodes_stay_scoped(tmp_path: Path) -> None:
    store = MemoryStore(Settings(data_dir=tmp_path, demo_mode="on"))
    await store.init()
    try:
        bible = SeriesBible(title="Glass House", logline="A different world.")
        characters = CharacterBible()
        record = await store.create_series(bible=bible, characters=characters)
        series_id = record["id"]
        assert series_id != DEFAULT_SERIES_ID
        assert record["slug"] == series_id

        other = await store.get_series_bible(series_id)
        other.season_question = "Who gets to leave?"
        await store.save_series_bible(series_id, other)
        assert (await store.get_series_bible(series_id)).season_question == "Who gets to leave?"
        assert (
            await store.get_series_bible(DEFAULT_SERIES_ID)
        ).season_question != "Who gets to leave?"

        episode = await store.create_episode(
            episode_id="ep-series001",
            title="Pilot",
            brief={},
            series_id=series_id,
        )
        assert episode["series_id"] == series_id
        assert episode["episode_number"] == 1
        assert await store.series_counts(series_id) == {
            "queued": 1,
            "total": 1,
        }
        assert await store.series_counts(DEFAULT_SERIES_ID) == {"total": 0}
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_legacy_singleton_database_migrates(tmp_path: Path) -> None:
    db_path = tmp_path / "lullaroo.db"
    series_data = {
        "title": "Old World",
        "logline": "Before series existed.",
        "premise": "A legacy bible.",
        "genre": "Gothic",
        "tone": "Cold",
        "rating": "PG-13",
        "world_rules": ["A rule"],
        "season_arc": ["A beat"],
        "motifs": ["Rain"],
        "continuity_ledger": [],
        "updated_at": "2026-01-01T00:00:00+00:00",
    }
    character_data = {"characters": [], "dynamics": [], "updated_at": "2026-01-01T00:00:00+00:00"}
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE series_bible (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE character_bible (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            data TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE episodes (
            id TEXT PRIMARY KEY,
            title TEXT,
            status TEXT NOT NULL DEFAULT 'queued',
            stage TEXT,
            gate TEXT,
            brief TEXT,
            summary TEXT,
            outline_title TEXT,
            logline TEXT,
            cliffhanger TEXT,
            genre TEXT,
            tone TEXT,
            audio_path TEXT,
            video_path TEXT,
            thumbnail_path TEXT,
            duration_seconds REAL,
            word_count INTEGER,
            score REAL,
            error TEXT,
            usage TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """
    )
    conn.execute(
        "INSERT INTO series_bible (id, data, updated_at) VALUES (1, ?, ?)",
        (json.dumps(series_data), "2026-01-01T00:00:00+00:00"),
    )
    conn.execute(
        "INSERT INTO character_bible (id, data, updated_at) VALUES (1, ?, ?)",
        (json.dumps(character_data), "2026-01-01T00:00:00+00:00"),
    )
    conn.execute(
        "INSERT INTO episodes (id, title, status, created_at, updated_at) "
        "VALUES ('ep-legacy001', 'Old Episode', 'completed', '2026-01-01', '2026-01-01')"
    )
    conn.commit()
    conn.close()

    store = MemoryStore(Settings(data_dir=tmp_path, demo_mode="on"))
    await store.init()
    try:
        record = await store.get_series(DEFAULT_SERIES_ID)
        assert record is not None
        assert record["bible"]["title"] == "Old World"
        episode = await store.get_episode("ep-legacy001")
        assert episode is not None
        assert episode["series_id"] == DEFAULT_SERIES_ID
        assert episode["episode_number"] == 1
    finally:
        await store.close()
