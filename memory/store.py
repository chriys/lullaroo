"""SQLite-backed memory for the studio.

Three things persist across episodes and server restarts:

* the **series bible** (world, rules, season arc, canon ledger),
* the **character bible** (cast, voices, secrets, relationships),
* the **episode table + event log** (history, statuses, human approvals).

Bibles are mirrored to readable JSON files on disk as well, so they can be
inspected or version-controlled outside the app.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import aiosqlite

from core.config import ROOT, Settings
from core.logging import get_logger
from core.utils import now_iso
from memory.models import CharacterBible, SeriesBible

logger = get_logger("lullaroo.memory")

SEED_DIR = Path(__file__).resolve().parent / "seed"

SCHEMA = """
CREATE TABLE IF NOT EXISTS series_bible (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS character_bible (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS episodes (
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
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    episode_id TEXT NOT NULL,
    ts TEXT NOT NULL,
    node TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'info',
    message TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_episode ON events (episode_id, id);
CREATE INDEX IF NOT EXISTS idx_episodes_created ON episodes (created_at DESC);
"""

EPISODE_FIELDS = {
    "title",
    "status",
    "stage",
    "gate",
    "brief",
    "summary",
    "outline_title",
    "logline",
    "cliffhanger",
    "genre",
    "tone",
    "audio_path",
    "video_path",
    "thumbnail_path",
    "duration_seconds",
    "word_count",
    "score",
    "error",
    "usage",
}
JSON_EPISODE_FIELDS = {"brief", "usage"}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


class MemoryStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._conn: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------- lifecycle
    async def init(self) -> None:
        self.settings.ensure_dirs()
        self._conn = await aiosqlite.connect(self.settings.db_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL")
        await self._conn.execute("PRAGMA busy_timeout=5000")
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()
        await self._seed_bibles()
        logger.info("memory store ready at %s", self.settings.db_path)

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("MemoryStore.init() has not been called")
        return self._conn

    async def _seed_bibles(self) -> None:
        async with self._lock:
            row = await (await self.conn.execute("SELECT COUNT(*) AS n FROM series_bible")).fetchone()
            if row and row["n"] == 0:
                series = SeriesBible.model_validate(
                    json.loads((SEED_DIR / "series_bible.json").read_text(encoding="utf-8"))
                )
                await self.conn.execute(
                    "INSERT INTO series_bible (id, data, updated_at) VALUES (1, ?, ?)",
                    (_json(series.model_dump()), series.updated_at),
                )
                await self.conn.commit()
                _atomic_write_json(self.settings.bibles_dir / "series_bible.json", series.model_dump())
                logger.info("seeded series bible: %s", series.title)
            row = await (
                await self.conn.execute("SELECT COUNT(*) AS n FROM character_bible")
            ).fetchone()
            if row and row["n"] == 0:
                characters = CharacterBible.model_validate(
                    json.loads((SEED_DIR / "character_bible.json").read_text(encoding="utf-8"))
                )
                await self.conn.execute(
                    "INSERT INTO character_bible (id, data, updated_at) VALUES (1, ?, ?)",
                    (_json(characters.model_dump()), characters.updated_at),
                )
                await self.conn.commit()
                _atomic_write_json(
                    self.settings.bibles_dir / "character_bible.json",
                    characters.model_dump(),
                )
                logger.info("seeded character bible: %d characters", len(characters.characters))

    # ---------------------------------------------------------------- bibles
    async def get_series_bible(self) -> SeriesBible:
        row = await (
            await self.conn.execute("SELECT data FROM series_bible WHERE id = 1")
        ).fetchone()
        if not row:
            return SeriesBible()
        return SeriesBible.model_validate(json.loads(row["data"]))

    async def save_series_bible(self, bible: SeriesBible) -> SeriesBible:
        bible.updated_at = now_iso()
        async with self._lock:
            await self.conn.execute(
                "INSERT INTO series_bible (id, data, updated_at) VALUES (1, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
                (_json(bible.model_dump()), bible.updated_at),
            )
            await self.conn.commit()
        _atomic_write_json(self.settings.bibles_dir / "series_bible.json", bible.model_dump())
        return bible

    async def get_character_bible(self) -> CharacterBible:
        row = await (
            await self.conn.execute("SELECT data FROM character_bible WHERE id = 1")
        ).fetchone()
        if not row:
            return CharacterBible()
        return CharacterBible.model_validate(json.loads(row["data"]))

    async def save_character_bible(self, bible: CharacterBible) -> CharacterBible:
        bible.updated_at = now_iso()
        async with self._lock:
            await self.conn.execute(
                "INSERT INTO character_bible (id, data, updated_at) VALUES (1, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
                (_json(bible.model_dump()), bible.updated_at),
            )
            await self.conn.commit()
        _atomic_write_json(
            self.settings.bibles_dir / "character_bible.json", bible.model_dump()
        )
        return bible

    # -------------------------------------------------------------- episodes
    async def create_episode(
        self,
        *,
        episode_id: str,
        title: str,
        brief: dict[str, Any],
        genre: str = "",
        tone: str = "",
    ) -> dict[str, Any]:
        stamp = now_iso()
        async with self._lock:
            await self.conn.execute(
                "INSERT INTO episodes (id, title, status, stage, brief, genre, tone, created_at, updated_at) "
                "VALUES (?, ?, 'queued', 'waiting for the room', ?, ?, ?, ?, ?)",
                (episode_id, title, _json(brief), genre, tone, stamp, stamp),
            )
            await self.conn.commit()
        episode = await self.get_episode(episode_id)
        assert episode is not None
        return episode

    async def update_episode(self, episode_id: str, **fields: Any) -> None:
        updates = {key: value for key, value in fields.items() if key in EPISODE_FIELDS}
        if not updates:
            return
        assignments: list[str] = []
        values: list[Any] = []
        for key, value in updates.items():
            assignments.append(f"{key} = ?")
            values.append(_json(value) if key in JSON_EPISODE_FIELDS else value)
        assignments.append("updated_at = ?")
        values.append(now_iso())
        values.append(episode_id)
        async with self._lock:
            await self.conn.execute(
                f"UPDATE episodes SET {', '.join(assignments)} WHERE id = ?", values
            )
            await self.conn.commit()

    async def get_episode(self, episode_id: str) -> dict[str, Any] | None:
        row = await (
            await self.conn.execute("SELECT * FROM episodes WHERE id = ?", (episode_id,))
        ).fetchone()
        return self._decode_episode(row) if row else None

    async def list_episodes(self, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        rows = await (
            await self.conn.execute(
                "SELECT * FROM episodes ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (limit, offset),
            )
        ).fetchall()
        return [self._decode_episode(row) for row in rows]

    async def recent_history(self, limit: int = 4) -> list[dict[str, Any]]:
        rows = await (
            await self.conn.execute(
                "SELECT id, title, logline, cliffhanger, summary, genre, tone, duration_seconds, created_at "
                "FROM episodes WHERE status = 'completed' ORDER BY created_at DESC LIMIT ?",
                (limit,),
            )
        ).fetchall()
        return [dict(row) for row in rows]

    async def mark_stale_runs_interrupted(self) -> int:
        async with self._lock:
            cursor = await self.conn.execute(
                "UPDATE episodes SET status = 'interrupted', updated_at = ? "
                "WHERE status = 'running'",
                (now_iso(),),
            )
            await self.conn.commit()
            return cursor.rowcount or 0

    @staticmethod
    def _decode_episode(row: aiosqlite.Row) -> dict[str, Any]:
        data = dict(row)
        for field in JSON_EPISODE_FIELDS:
            raw = data.get(field)
            if raw:
                try:
                    data[field] = json.loads(raw)
                except json.JSONDecodeError:
                    data[field] = None
        return data

    # ---------------------------------------------------------------- events
    async def add_events(self, episode_id: str, events: list[dict[str, Any]]) -> None:
        if not events:
            return
        rows = [
            (
                episode_id,
                event.get("ts") or now_iso(),
                event.get("node", "system"),
                event.get("level", "info"),
                str(event.get("message", ""))[:2000],
            )
            for event in events
        ]
        async with self._lock:
            await self.conn.executemany(
                "INSERT INTO events (episode_id, ts, node, level, message) VALUES (?, ?, ?, ?, ?)",
                rows,
            )
            await self.conn.commit()

    async def count_events(self, episode_id: str) -> int:
        row = await (
            await self.conn.execute(
                "SELECT COUNT(*) AS n FROM events WHERE episode_id = ?", (episode_id,)
            )
        ).fetchone()
        return int(row["n"]) if row else 0

    async def list_events(self, episode_id: str, limit: int = 500) -> list[dict[str, Any]]:
        rows = await (
            await self.conn.execute(
                "SELECT * FROM events WHERE episode_id = ? ORDER BY id ASC LIMIT ?",
                (episode_id, limit),
            )
        ).fetchall()
        return [dict(row) for row in rows]


def seed_path(name: str) -> Path:
    return SEED_DIR / name


__all__ = ["MemoryStore", "ROOT", "seed_path"]
