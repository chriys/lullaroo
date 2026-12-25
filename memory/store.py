"""SQLite-backed memory for the studio.

Everything is scoped to a **series**:

* the **series record** (slug, status, timestamps),
* the **series bible** (world, rules, season arc, canon ledger),
* the **character bible** (cast, voices, secrets, relationships),
* the **episode table + event log** (history, statuses, human approvals).

Bibles are mirrored to readable JSON files on disk under ``bibles/<series>/`` as
well, so they can be inspected or version-controlled outside the app.  The old
singleton tables from the first version of Lullaroo are migrated in place.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import aiosqlite

from core.config import ROOT, Settings
from core.logging import get_logger
from core.pronunciation import term_key
from core.utils import now_iso, slugify
from core.voices import archetype_for
from memory.accounts import AccountsMixin
from memory.models import CharacterBible, PronunciationEntry, SeriesBible

logger = get_logger("lullaroo.memory")

SEED_DIR = Path(__file__).resolve().parent / "seed"
DEFAULT_SERIES_ID = "salt-house"
DEFAULT_SERIES_SLUG = "the-salt-house"

SCHEMA = """
CREATE TABLE IF NOT EXISTS series (
    id TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS series_bibles (
    series_id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS character_bibles (
    series_id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS character_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    series_id TEXT NOT NULL,
    episode_id TEXT,
    episode_number INTEGER,
    kind TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    changes TEXT NOT NULL DEFAULT '[]',
    data TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_character_snapshots_series
    ON character_snapshots(series_id, id);
CREATE TABLE IF NOT EXISTS pronunciations (
    series_id TEXT NOT NULL,
    term_key TEXT NOT NULL,
    term TEXT NOT NULL,
    say_as TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    locked INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'director',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (series_id, term_key)
);
CREATE TABLE IF NOT EXISTS pronunciation_dismissals (
    series_id TEXT NOT NULL,
    term_key TEXT NOT NULL,
    PRIMARY KEY (series_id, term_key)
);
CREATE TABLE IF NOT EXISTS episodes (
    id TEXT PRIMARY KEY,
    series_id TEXT NOT NULL DEFAULT 'salt-house',
    episode_number INTEGER,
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
CREATE TABLE IF NOT EXISTS episode_versions (
    episode_id TEXT NOT NULL,
    language TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    error TEXT NOT NULL DEFAULT '',
    data TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (episode_id, language)
);
CREATE INDEX IF NOT EXISTS idx_events_episode ON events (episode_id, id);
CREATE INDEX IF NOT EXISTS idx_episodes_created ON episodes (created_at DESC);
"""

EPISODE_FIELDS = {
    "series_id",
    "episode_number",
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


class PronunciationLocked(Exception):
    """A locked pronunciation was asked to change; locked entries never do."""

    def __init__(self, term: str) -> None:
        super().__init__(f"'{term}' is locked. Unlock it before changing it.")
        self.term = term


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


class MemoryStore(AccountsMixin):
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
        await self._migrate_episodes()
        await self._migrate_pronunciations()
        await self._init_accounts()
        await self._seed_series()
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

    async def _episode_columns(self) -> set[str]:
        rows = await (await self.conn.execute("PRAGMA table_info(episodes)")).fetchall()
        return {row["name"] for row in rows}

    async def _migrate_pronunciations(self) -> None:
        """Lexicons created before suggestions existed are all the director's."""
        rows = await (await self.conn.execute("PRAGMA table_info(pronunciations)")).fetchall()
        if "source" not in {row["name"] for row in rows}:
            await self.conn.execute(
                "ALTER TABLE pronunciations ADD COLUMN source TEXT NOT NULL DEFAULT 'director'"
            )
            await self.conn.commit()
            logger.info("migrated pronunciations: added source")

    async def _migrate_episodes(self) -> None:
        """Add multi-series columns to databases created before this feature."""
        columns = await self._episode_columns()
        if "series_id" not in columns:
            await self.conn.execute(
                "ALTER TABLE episodes ADD COLUMN series_id TEXT NOT NULL "
                f"DEFAULT '{DEFAULT_SERIES_ID}'"
            )
            logger.info("migrated episodes: added series_id")
        if "episode_number" not in columns:
            await self.conn.execute("ALTER TABLE episodes ADD COLUMN episode_number INTEGER")
            logger.info("migrated episodes: added episode_number")

        # Give pre-series episodes stable numbers inside their (default) series.
        rows = await (
            await self.conn.execute(
                "SELECT id, series_id FROM episodes WHERE episode_number IS NULL "
                "ORDER BY created_at ASC"
            )
        ).fetchall()
        counters: dict[str, int] = {}
        for row in rows:
            series_id = row["series_id"] or DEFAULT_SERIES_ID
            if series_id not in counters:
                current = await (
                    await self.conn.execute(
                        "SELECT COALESCE(MAX(episode_number), 0) AS n FROM episodes "
                        "WHERE series_id = ?",
                        (series_id,),
                    )
                ).fetchone()
                counters[series_id] = int(current["n"] or 0)
            counters[series_id] += 1
            await self.conn.execute(
                "UPDATE episodes SET episode_number = ?, series_id = ? WHERE id = ?",
                (counters[series_id], series_id, row["id"]),
            )
        if rows:
            await self.conn.commit()
            logger.info("migrated %d episode(s) into series scope", len(rows))
        await self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_episodes_series "
            "ON episodes (series_id, created_at DESC)"
        )
        await self.conn.commit()

    async def _legacy_bible(self, table: str) -> dict[str, Any] | None:
        """Read the pre-multi-series singleton bible if it still exists."""
        try:
            row = await (
                await self.conn.execute(f"SELECT data FROM {table} WHERE id = 1")
            ).fetchone()
        except aiosqlite.OperationalError:
            return None
        if not row:
            return None
        try:
            data = json.loads(row["data"])
        except json.JSONDecodeError:
            return None
        return data if isinstance(data, dict) else None

    async def _seed_series(self) -> None:
        async with self._lock:
            row = await (await self.conn.execute("SELECT COUNT(*) AS n FROM series")).fetchone()
            if row and row["n"] == 0:
                series_data = await self._legacy_bible("series_bible")
                if series_data is None:
                    series_data = json.loads(
                        (SEED_DIR / "series_bible.json").read_text(encoding="utf-8")
                    )
                character_data = await self._legacy_bible("character_bible")
                if character_data is None:
                    character_data = json.loads(
                        (SEED_DIR / "character_bible.json").read_text(encoding="utf-8")
                    )

                bible = SeriesBible.model_validate(series_data)
                _apply_series_defaults(bible)
                characters = CharacterBible.model_validate(character_data)
                stamp = now_iso()
                await self.conn.execute(
                    "INSERT INTO series (id, slug, status, created_at, updated_at) "
                    "VALUES (?, ?, 'active', ?, ?)",
                    (DEFAULT_SERIES_ID, DEFAULT_SERIES_SLUG, stamp, stamp),
                )
                await self.conn.execute(
                    "INSERT INTO series_bibles (series_id, data, updated_at) VALUES (?, ?, ?)",
                    (DEFAULT_SERIES_ID, _json(bible.model_dump()), bible.updated_at),
                )
                await self.conn.execute(
                    "INSERT INTO character_bibles (series_id, data, updated_at) VALUES (?, ?, ?)",
                    (
                        DEFAULT_SERIES_ID,
                        _json(characters.model_dump()),
                        characters.updated_at,
                    ),
                )
                await self.conn.commit()
                self._write_bibles(DEFAULT_SERIES_ID, bible, characters)
                logger.info("seeded series: %s", bible.title)

    # --------------------------------------------------------------- series
    async def list_series(
        self, include_archived: bool = True, owner_id: str | None = None
    ) -> list[dict[str, Any]]:
        """All series, or only ``owner_id``'s when given."""
        conditions: list[str] = []
        params: list[Any] = []
        if not include_archived:
            conditions.append("s.status != 'archived'")
        if owner_id is not None:
            conditions.append("s.owner_id = ?")
            params.append(owner_id)
        clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        rows = await (
            await self.conn.execute(
                "SELECT s.*, b.data AS bible FROM series s "
                f"LEFT JOIN series_bibles b ON b.series_id = s.id {clause} "
                "ORDER BY CASE s.status WHEN 'active' THEN 0 WHEN 'developing' THEN 1 "
                "ELSE 2 END, s.updated_at DESC",
                params,
            )
        ).fetchall()
        return [self._decode_series(row) for row in rows]

    async def get_series(self, series_id: str) -> dict[str, Any] | None:
        row = await (
            await self.conn.execute(
                "SELECT s.*, b.data AS bible FROM series s "
                "LEFT JOIN series_bibles b ON b.series_id = s.id WHERE s.id = ?",
                (series_id,),
            )
        ).fetchone()
        return self._decode_series(row) if row else None

    async def find_series_by_slug(self, slug: str) -> dict[str, Any] | None:
        row = await (
            await self.conn.execute(
                "SELECT id FROM series WHERE slug = ?", (slug,)
            )
        ).fetchone()
        return await self.get_series(row["id"]) if row else None

    async def create_series(
        self,
        *,
        bible: SeriesBible,
        characters: CharacterBible,
        status: str = "active",
        owner_id: str | None = None,
    ) -> dict[str, Any]:
        base = slugify(bible.title, fallback="series")
        async with self._lock:
            slug = base
            series_id = base
            suffix = 2
            while await self._series_exists(series_id, slug):
                slug = f"{base}-{suffix}"
                series_id = slug
                suffix += 1
            stamp = now_iso()
            bible.updated_at = bible.updated_at or stamp
            characters.updated_at = characters.updated_at or stamp
            await self.conn.execute(
                "INSERT INTO series (id, slug, status, owner_id, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (series_id, slug, status, owner_id, stamp, stamp),
            )
            await self.conn.execute(
                "INSERT INTO series_bibles (series_id, data, updated_at) VALUES (?, ?, ?)",
                (series_id, _json(bible.model_dump()), bible.updated_at),
            )
            await self.conn.execute(
                "INSERT INTO character_bibles (series_id, data, updated_at) VALUES (?, ?, ?)",
                (series_id, _json(characters.model_dump()), characters.updated_at),
            )
            await self.conn.commit()
        self._write_bibles(series_id, bible, characters)
        logger.info("created series id=%s title=%s", series_id, bible.title)
        record = await self.get_series(series_id)
        assert record is not None
        return record

    async def _series_exists(self, series_id: str, slug: str) -> bool:
        row = await (
            await self.conn.execute(
                "SELECT 1 FROM series WHERE id = ? OR slug = ? LIMIT 1",
                (series_id, slug),
            )
        ).fetchone()
        return bool(row)

    async def update_series_status(
        self, series_id: str, status: str
    ) -> dict[str, Any] | None:
        if status not in {"developing", "active", "archived"}:
            raise ValueError(f"Unknown series status: {status}")
        stamp = now_iso()
        async with self._lock:
            await self.conn.execute(
                "UPDATE series SET status = ?, updated_at = ? WHERE id = ?",
                (status, stamp, series_id),
            )
            await self.conn.commit()
        return await self.get_series(series_id)

    async def series_counts(self, series_id: str) -> dict[str, int]:
        rows = await (
            await self.conn.execute(
                "SELECT status, COUNT(*) AS n FROM episodes WHERE series_id = ? GROUP BY status",
                (series_id,),
            )
        ).fetchall()
        counts = {row["status"]: int(row["n"]) for row in rows}
        counts["total"] = sum(counts.values())
        return counts

    async def latest_episode(self, series_id: str) -> dict[str, Any] | None:
        row = await (
            await self.conn.execute(
                "SELECT * FROM episodes WHERE series_id = ? "
                "ORDER BY created_at DESC, id DESC LIMIT 1",
                (series_id,),
            )
        ).fetchone()
        return self._decode_episode(row) if row else None

    @staticmethod
    def _decode_series(row: aiosqlite.Row) -> dict[str, Any]:
        data = dict(row)
        raw = data.pop("bible", None)
        bible: dict[str, Any] | None = None
        if raw:
            try:
                bible = json.loads(raw)
            except json.JSONDecodeError:
                bible = None
        data["bible"] = bible
        return data

    # ---------------------------------------------------------------- bibles
    async def get_series_bible(self, series_id: str = DEFAULT_SERIES_ID) -> SeriesBible:
        row = await (
            await self.conn.execute(
                "SELECT data FROM series_bibles WHERE series_id = ?", (series_id,)
            )
        ).fetchone()
        if not row:
            return SeriesBible()
        return SeriesBible.model_validate(json.loads(row["data"]))

    async def save_series_bible(
        self, series_id: str, bible: SeriesBible
    ) -> SeriesBible:
        bible.updated_at = now_iso()
        async with self._lock:
            await self.conn.execute(
                "INSERT INTO series_bibles (series_id, data, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(series_id) DO UPDATE SET data = excluded.data, "
                "updated_at = excluded.updated_at",
                (series_id, _json(bible.model_dump()), bible.updated_at),
            )
            await self.conn.execute(
                "UPDATE series SET updated_at = ? WHERE id = ?",
                (bible.updated_at, series_id),
            )
            await self.conn.commit()
        _atomic_write_json(
            self.settings.bibles_dir / series_id / "series_bible.json",
            bible.model_dump(),
        )
        return bible

    async def get_character_bible(
        self, series_id: str = DEFAULT_SERIES_ID
    ) -> CharacterBible:
        row = await (
            await self.conn.execute(
                "SELECT data FROM character_bibles WHERE series_id = ?", (series_id,)
            )
        ).fetchone()
        if not row:
            return CharacterBible()
        bible = CharacterBible.model_validate(json.loads(row["data"]))
        # Bibles written before the provider split stored OpenAI voice names.
        for character in bible.characters:
            character.voice = archetype_for(character.voice)
        return bible

    async def save_character_bible(
        self, series_id: str, bible: CharacterBible
    ) -> CharacterBible:
        bible.updated_at = now_iso()
        async with self._lock:
            await self.conn.execute(
                "INSERT INTO character_bibles (series_id, data, updated_at) "
                "VALUES (?, ?, ?) ON CONFLICT(series_id) DO UPDATE SET data = excluded.data, "
                "updated_at = excluded.updated_at",
                (series_id, _json(bible.model_dump()), bible.updated_at),
            )
            await self.conn.execute(
                "UPDATE series SET updated_at = ? WHERE id = ?",
                (bible.updated_at, series_id),
            )
            await self.conn.commit()
        _atomic_write_json(
            self.settings.bibles_dir / series_id / "character_bible.json",
            bible.model_dump(),
        )
        return bible

    # ------------------------------------------------------ pronunciations
    async def list_pronunciations(self, series_id: str) -> list[PronunciationEntry]:
        rows = await (
            await self.conn.execute(
                "SELECT * FROM pronunciations WHERE series_id = ? ORDER BY term COLLATE NOCASE",
                (series_id,),
            )
        ).fetchall()
        return [self._decode_pronunciation(row) for row in rows]

    async def get_pronunciation(self, series_id: str, term: str) -> PronunciationEntry | None:
        row = await (
            await self.conn.execute(
                "SELECT * FROM pronunciations WHERE series_id = ? AND term_key = ?",
                (series_id, term_key(term)),
            )
        ).fetchone()
        return self._decode_pronunciation(row) if row else None

    async def pronunciation_map(self, series_id: str) -> dict[str, str]:
        """term → say_as for rendering: the director's entries, locked or trial.

        Suggestions are not spoken until the director accepts them.
        """
        return {
            entry.term: entry.say_as
            for entry in await self.list_pronunciations(series_id)
            if entry.source == "director"
        }

    async def save_pronunciation(
        self, series_id: str, term: str, say_as: str, note: str = ""
    ) -> PronunciationEntry:
        """Create or change an entry. A locked entry never changes."""
        clean_term = " ".join(term.split())
        clean_say = " ".join(say_as.split())
        if not term_key(clean_term) or not clean_say:
            raise ValueError("A pronunciation needs a term and how to say it")
        async with self._lock:
            row = await (
                await self.conn.execute(
                    "SELECT locked FROM pronunciations WHERE series_id = ? AND term_key = ?",
                    (series_id, term_key(clean_term)),
                )
            ).fetchone()
            if row and row["locked"]:
                raise PronunciationLocked(clean_term)
            await self.conn.execute(
                "INSERT INTO pronunciations "
                "(series_id, term_key, term, say_as, note, locked, source, updated_at) "
                "VALUES (?, ?, ?, ?, ?, 0, 'director', ?) "
                "ON CONFLICT(series_id, term_key) DO UPDATE SET "
                "say_as = excluded.say_as, note = excluded.note, source = 'director', "
                "updated_at = excluded.updated_at",
                (series_id, term_key(clean_term), clean_term, clean_say, note.strip(), now_iso()),
            )
            await self.conn.execute(
                "DELETE FROM pronunciation_dismissals WHERE series_id = ? AND term_key = ?",
                (series_id, term_key(clean_term)),
            )
            await self.conn.commit()
        saved = await self.get_pronunciation(series_id, clean_term)
        assert saved is not None
        return saved

    async def set_pronunciation_lock(
        self, series_id: str, term: str, locked: bool
    ) -> PronunciationEntry | None:
        async with self._lock:
            await self.conn.execute(
                "UPDATE pronunciations SET locked = ?, updated_at = ?, "
                "source = CASE WHEN ? THEN 'director' ELSE source END "
                "WHERE series_id = ? AND term_key = ?",
                (int(locked), now_iso(), int(locked), series_id, term_key(term)),
            )
            await self.conn.commit()
        return await self.get_pronunciation(series_id, term)

    async def delete_pronunciation(self, series_id: str, term: str) -> bool:
        """Remove an entry. A locked entry is never deleted."""
        async with self._lock:
            row = await (
                await self.conn.execute(
                    "SELECT locked FROM pronunciations WHERE series_id = ? AND term_key = ?",
                    (series_id, term_key(term)),
                )
            ).fetchone()
            if row is None:
                return False
            if row["locked"]:
                raise PronunciationLocked(term)
            await self.conn.execute(
                "DELETE FROM pronunciations WHERE series_id = ? AND term_key = ?",
                (series_id, term_key(term)),
            )
            # Never suggest a word the director removed.
            await self.conn.execute(
                "INSERT OR IGNORE INTO pronunciation_dismissals (series_id, term_key) "
                "VALUES (?, ?)",
                (series_id, term_key(term)),
            )
            await self.conn.commit()
        return True

    async def accept_pronunciation(self, series_id: str, term: str) -> PronunciationEntry | None:
        """Turn a suggestion into a director entry, so it is spoken."""
        async with self._lock:
            await self.conn.execute(
                "UPDATE pronunciations SET source = 'director', updated_at = ? "
                "WHERE series_id = ? AND term_key = ?",
                (now_iso(), series_id, term_key(term)),
            )
            await self.conn.commit()
        return await self.get_pronunciation(series_id, term)

    async def pronunciation_skip_keys(self, series_id: str) -> set[str]:
        """Terms the scout must leave alone: already listed or dismissed."""
        rows = await (
            await self.conn.execute(
                "SELECT term_key FROM pronunciations WHERE series_id = ? "
                "UNION SELECT term_key FROM pronunciation_dismissals WHERE series_id = ?",
                (series_id, series_id),
            )
        ).fetchall()
        return {row["term_key"] for row in rows}

    async def add_pronunciation_suggestions(
        self, series_id: str, suggestions: list[tuple[str, str, str]]
    ) -> list[PronunciationEntry]:
        """Insert (term, say_as, reason) suggestions for words not yet listed or dismissed."""
        skip = await self.pronunciation_skip_keys(series_id)
        added: list[str] = []
        async with self._lock:
            for term, say_as, reason in suggestions:
                clean_term = " ".join(term.split())
                clean_say = " ".join(say_as.split())
                key = term_key(clean_term)
                if not key or not clean_say or key in skip or clean_say.casefold() == key:
                    continue
                await self.conn.execute(
                    "INSERT OR IGNORE INTO pronunciations "
                    "(series_id, term_key, term, say_as, note, locked, source, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, 0, 'suggested', ?)",
                    (series_id, key, clean_term, clean_say, reason.strip()[:300], now_iso()),
                )
                skip.add(key)
                added.append(clean_term)
            await self.conn.commit()
        entries = [await self.get_pronunciation(series_id, term) for term in added]
        return [entry for entry in entries if entry is not None]

    @staticmethod
    def _decode_pronunciation(row: aiosqlite.Row) -> PronunciationEntry:
        return PronunciationEntry(
            term=row["term"],
            say_as=row["say_as"],
            note=row["note"],
            locked=bool(row["locked"]),
            source=row["source"],
            updated_at=row["updated_at"],
        )

    # ------------------------------------------------- character evolution
    async def record_character_snapshot(
        self,
        series_id: str,
        bible: CharacterBible,
        *,
        kind: str,
        episode_id: str | None = None,
        episode_number: int | None = None,
        changes: list[dict[str, Any]] | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        """Store the cast as it stands now. ``kind`` is episode, edit or rollback.

        An episode keeps one snapshot: recording it again (a rewrite after the
        script gate) replaces the earlier one.
        """
        created_at = now_iso()
        async with self._lock:
            if kind == "episode" and episode_id:
                await self.conn.execute(
                    "DELETE FROM character_snapshots WHERE kind = 'episode' AND episode_id = ?",
                    (episode_id,),
                )
            cursor = await self.conn.execute(
                "INSERT INTO character_snapshots "
                "(series_id, episode_id, episode_number, kind, note, changes, data, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    series_id,
                    episode_id,
                    episode_number,
                    kind,
                    note,
                    _json(changes or []),
                    _json(bible.model_dump()),
                    created_at,
                ),
            )
            await self.conn.commit()
            snapshot_id = cursor.lastrowid
        snapshot = await self.get_character_snapshot(series_id, int(snapshot_id or 0))
        assert snapshot is not None
        return snapshot

    async def list_character_snapshots(self, series_id: str) -> list[dict[str, Any]]:
        rows = await (
            await self.conn.execute(
                "SELECT * FROM character_snapshots WHERE series_id = ? ORDER BY id",
                (series_id,),
            )
        ).fetchall()
        return [self._decode_snapshot(row) for row in rows]

    async def get_character_snapshot(
        self, series_id: str, snapshot_id: int
    ) -> dict[str, Any] | None:
        row = await (
            await self.conn.execute(
                "SELECT * FROM character_snapshots WHERE series_id = ? AND id = ?",
                (series_id, snapshot_id),
            )
        ).fetchone()
        return self._decode_snapshot(row) if row else None

    async def snapshot_before_episode(
        self, series_id: str, episode_number: int | None
    ) -> dict[str, Any] | None:
        """The latest episode snapshot from an earlier episode: the cast going in."""
        if not episode_number:
            return None
        row = await (
            await self.conn.execute(
                "SELECT * FROM character_snapshots WHERE series_id = ? AND kind = 'episode' "
                "AND episode_number < ? ORDER BY episode_number DESC, id DESC LIMIT 1",
                (series_id, episode_number),
            )
        ).fetchone()
        return self._decode_snapshot(row) if row else None

    @staticmethod
    def _decode_snapshot(row: aiosqlite.Row) -> dict[str, Any]:
        data = dict(row)
        data["changes"] = json.loads(data.get("changes") or "[]")
        data["data"] = CharacterBible.model_validate(json.loads(data["data"])).model_dump()
        return data

    def _write_bibles(
        self, series_id: str, bible: SeriesBible, characters: CharacterBible
    ) -> None:
        base = self.settings.bibles_dir / series_id
        _atomic_write_json(base / "series_bible.json", bible.model_dump())
        _atomic_write_json(base / "character_bible.json", characters.model_dump())

    # -------------------------------------------------------------- episodes
    async def create_episode(
        self,
        *,
        episode_id: str,
        title: str,
        brief: dict[str, Any],
        series_id: str = DEFAULT_SERIES_ID,
        episode_number: int | None = None,
        genre: str = "",
        tone: str = "",
    ) -> dict[str, Any]:
        stamp = now_iso()
        async with self._lock:
            if episode_number is None:
                row = await (
                    await self.conn.execute(
                        "SELECT COALESCE(MAX(episode_number), 0) AS n FROM episodes "
                        "WHERE series_id = ?",
                        (series_id,),
                    )
                ).fetchone()
                episode_number = int(row["n"] or 0) + 1
            await self.conn.execute(
                "INSERT INTO episodes "
                "(id, series_id, episode_number, title, status, stage, brief, genre, tone, "
                "created_at, updated_at) "
                "VALUES (?, ?, ?, ?, 'queued', 'waiting for the room', ?, ?, ?, ?, ?)",
                (
                    episode_id,
                    series_id,
                    episode_number,
                    title,
                    _json(brief),
                    genre,
                    tone,
                    stamp,
                    stamp,
                ),
            )
            await self.conn.execute(
                "UPDATE series SET updated_at = ? WHERE id = ?", (stamp, series_id)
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

    async def list_episodes(
        self,
        limit: int = 50,
        offset: int = 0,
        series_id: str | None = None,
        owner_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Newest first; ``owner_id`` keeps only episodes of that user's series."""
        if owner_id is not None:
            params: list[Any] = [owner_id]
            series_clause = ""
            if series_id:
                series_clause = "AND e.series_id = ? "
                params.append(series_id)
            rows = await (
                await self.conn.execute(
                    "SELECT e.* FROM episodes e JOIN series s ON s.id = e.series_id "
                    f"WHERE s.owner_id = ? {series_clause}"
                    "ORDER BY e.created_at DESC LIMIT ? OFFSET ?",
                    (*params, limit, offset),
                )
            ).fetchall()
            return [self._decode_episode(row) for row in rows]
        if series_id:
            rows = await (
                await self.conn.execute(
                    "SELECT * FROM episodes WHERE series_id = ? "
                    "ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (series_id, limit, offset),
                )
            ).fetchall()
        else:
            rows = await (
                await self.conn.execute(
                    "SELECT * FROM episodes ORDER BY created_at DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                )
            ).fetchall()
        return [self._decode_episode(row) for row in rows]

    async def recent_history(
        self, limit: int = 4, series_id: str | None = None
    ) -> list[dict[str, Any]]:
        if series_id:
            rows = await (
                await self.conn.execute(
                    "SELECT id, title, logline, cliffhanger, summary, genre, tone, "
                    "duration_seconds, created_at FROM episodes "
                    "WHERE status = 'completed' AND series_id = ? "
                    "ORDER BY created_at DESC LIMIT ?",
                    (series_id, limit),
                )
            ).fetchall()
        else:
            rows = await (
                await self.conn.execute(
                    "SELECT id, title, logline, cliffhanger, summary, genre, tone, "
                    "duration_seconds, created_at FROM episodes "
                    "WHERE status = 'completed' ORDER BY created_at DESC LIMIT ?",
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
        data["series_id"] = data.get("series_id") or DEFAULT_SERIES_ID
        return data

    # ------------------------------------------------------ language versions
    async def save_episode_version(
        self,
        episode_id: str,
        language: str,
        *,
        status: str | None = None,
        error: str | None = None,
        data: dict[str, Any] | None = None,
    ) -> None:
        """Create the version or update only the fields given."""
        stamp = now_iso()
        async with self._lock:
            await self.conn.execute(
                "INSERT INTO episode_versions (episode_id, language, created_at, updated_at) "
                "VALUES (?, ?, ?, ?) ON CONFLICT (episode_id, language) DO NOTHING",
                (episode_id, language, stamp, stamp),
            )
            await self.conn.execute(
                "UPDATE episode_versions SET status = COALESCE(?, status), "
                "error = COALESCE(?, error), data = COALESCE(?, data), updated_at = ? "
                "WHERE episode_id = ? AND language = ?",
                (
                    status,
                    error,
                    _json(data) if data is not None else None,
                    stamp,
                    episode_id,
                    language,
                ),
            )
            await self.conn.commit()

    async def get_episode_version(self, episode_id: str, language: str) -> dict[str, Any] | None:
        versions = await self.list_episode_versions(episode_id)
        return next((item for item in versions if item["language"] == language), None)

    async def list_episode_versions(self, episode_id: str) -> list[dict[str, Any]]:
        rows = await (
            await self.conn.execute(
                "SELECT * FROM episode_versions WHERE episode_id = ? ORDER BY language",
                (episode_id,),
            )
        ).fetchall()
        return [{**dict(row), "data": json.loads(row["data"])} for row in rows]

    async def ready_languages(self, episode_ids: list[str]) -> dict[str, list[str]]:
        """Episode id → the extra languages it can be heard or read in."""
        if not episode_ids:
            return {}
        marks = ", ".join("?" for _ in episode_ids)
        rows = await (
            await self.conn.execute(
                "SELECT episode_id, language FROM episode_versions "  # noqa: S608 - placeholders
                f"WHERE status = 'ready' AND episode_id IN ({marks}) ORDER BY language",
                tuple(episode_ids),
            )
        ).fetchall()
        found: dict[str, list[str]] = {}
        for row in rows:
            found.setdefault(row["episode_id"], []).append(row["language"])
        return found

    async def mark_stale_versions_failed(self) -> int:
        async with self._lock:
            cursor = await self.conn.execute(
                "UPDATE episode_versions SET status = 'failed', updated_at = ?, "
                "error = 'The studio restarted while this version was being made. Try again.' "
                "WHERE status NOT IN ('ready', 'failed')",
                (now_iso(),),
            )
            await self.conn.commit()
            return cursor.rowcount or 0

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


def _apply_series_defaults(bible: SeriesBible) -> None:
    """Fill the new multi-series metadata on a legacy/seeded bible."""
    if not bible.engine_id or bible.engine_id == "custom":
        bible.engine_id = "gothic-haunting"
    if not bible.season_question:
        bible.season_question = "Who is the island protecting — and what will it cost to know?"
    if not bible.episode_loop:
        bible.episode_loop = (
            "One salvage milestone forces one relational breach; every answer opens a "
            "deeper question."
        )
    if not bible.tropes:
        bible.tropes = ["enemies-to-lovers", "forced proximity", "small-town secret"]
    if not bible.visual_signature:
        bible.visual_signature = (
            "Salt-bleached gothic: cold teal fog, amber lantern light, wet stone, "
            "cinematic 35mm, faces half-lost to weather."
        )
    if not bible.voice_signature:
        bible.voice_signature = (
            "Close-mic intimacy, rain and water always under the mix, silence used as a "
            "threat rather than a pause."
        )
    if not bible.content_notes:
        bible.content_notes = "PG-13 · grief, drowning, family violence, adult romance."
    if not bible.format:
        bible.format = "Daily audio drama · 15 min"


def seed_path(name: str) -> Path:
    return SEED_DIR / name


__all__ = [
    "DEFAULT_SERIES_ID",
    "DEFAULT_SERIES_SLUG",
    "MemoryStore",
    "ROOT",
    "seed_path",
]
