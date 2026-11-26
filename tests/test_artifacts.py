"""Artifact paths must never escape an episode directory."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.artifacts import ArtifactStore, InvalidEpisodeId


@pytest.fixture()
def store(tmp_path: Path) -> ArtifactStore:
    return ArtifactStore(tmp_path)


def test_round_trip(store: ArtifactStore) -> None:
    episode = "ep-1234abcd"
    store.write_json(episode, "package/manifest.json", {"id": episode})
    assert store.read_json(episode, "package/manifest.json") == {"id": episode}
    assert store.exists(episode, "package/manifest.json")
    assert "package/manifest.json" in store.files(episode)


def test_rejects_traversal(store: ArtifactStore) -> None:
    with pytest.raises(ValueError):
        store.write_text("ep-1234abcd", "../escape.txt", "nope")
    with pytest.raises(ValueError):
        store.resolve("ep-1234abcd", "images/../../escape.png")


def test_rejects_invalid_episode_id(store: ArtifactStore) -> None:
    for bad in ("../etc", "EP-UPPER", "abc", "bad id"):
        with pytest.raises(InvalidEpisodeId):
            store.episode_dir(bad)


def test_relative_path(store: ArtifactStore) -> None:
    episode = "ep-1234abcd"
    path = store.write_text(episode, "script.md", "hello")
    assert store.relative(episode, path) == "script.md"
