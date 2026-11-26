"""File read/write tool scoped to a single episode directory.

Every path is resolved and checked against the episode folder so agents can
freely name artifacts without being able to escape the data directory.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

EPISODE_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{3,63}$")


class InvalidEpisodeId(ValueError):
    pass


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def episode_dir(self, episode_id: str, *, create: bool = True) -> Path:
        if not EPISODE_ID_PATTERN.match(episode_id):
            raise InvalidEpisodeId(f"Invalid episode id: {episode_id!r}")
        path = (self.root / episode_id).resolve()
        if not path.is_relative_to(self.root):
            raise InvalidEpisodeId(f"Episode path escapes data dir: {episode_id!r}")
        if create:
            path.mkdir(parents=True, exist_ok=True)
        return path

    def resolve(self, episode_id: str, relative: str, *, create_parent: bool = False) -> Path:
        base = self.episode_dir(episode_id)
        path = (base / relative).resolve()
        if not path.is_relative_to(base):
            raise ValueError(f"Artifact path escapes episode dir: {relative!r}")
        if create_parent:
            path.parent.mkdir(parents=True, exist_ok=True)
        return path

    # ------------------------------------------------------------------ write
    def write_text(self, episode_id: str, relative: str, content: str) -> Path:
        path = self.resolve(episode_id, relative, create_parent=True)
        path.write_text(content, encoding="utf-8")
        return path

    def write_bytes(self, episode_id: str, relative: str, content: bytes) -> Path:
        path = self.resolve(episode_id, relative, create_parent=True)
        path.write_bytes(content)
        return path

    def write_json(self, episode_id: str, relative: str, data: Any) -> Path:
        return self.write_text(
            episode_id, relative, json.dumps(data, ensure_ascii=False, indent=2)
        )

    # ------------------------------------------------------------------- read
    def read_text(self, episode_id: str, relative: str) -> str:
        return self.resolve(episode_id, relative).read_text(encoding="utf-8")

    def read_json(self, episode_id: str, relative: str) -> Any:
        return json.loads(self.read_text(episode_id, relative))

    def exists(self, episode_id: str, relative: str) -> bool:
        try:
            return self.resolve(episode_id, relative).is_file()
        except (ValueError, InvalidEpisodeId):
            return False

    def relative(self, episode_id: str, path: Path | str) -> str:
        return str(Path(path).resolve().relative_to(self.episode_dir(episode_id)))

    def files(self, episode_id: str) -> list[str]:
        base = self.episode_dir(episode_id, create=False)
        if not base.exists():
            return []
        return sorted(str(path.relative_to(base)) for path in base.rglob("*") if path.is_file())
