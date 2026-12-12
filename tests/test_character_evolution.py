"""Character evolution: per-episode snapshots, history and the actions built on them."""

from __future__ import annotations

from pathlib import Path

import pytest

from agents.character_chronicler import apply_evolution, demo_evolution
from api.schemas import EditCharacterRequest, RerunEpisodeRequest, RollbackCharactersRequest
from core.config import Settings
from memory.models import (
    CHARACTER_HISTORY_LIMIT,
    Character,
    CharacterBible,
    CharacterChange,
    CharacterEvolution,
)
from memory.store import DEFAULT_SERIES_ID, MemoryStore


def cast() -> CharacterBible:
    return CharacterBible(
        characters=[
            Character(
                id="mara-voss",
                name="Mara Voss",
                role="lead",
                arc_state="Searching for her sister.",
                relationships={"elias-thorne": "Distrusts him."},
            ),
            Character(id="elias-thorne", name="Elias Thorne", role="co-lead"),
            Character(id="june-voss", name="June Voss", role="guest"),
        ]
    )


def test_apply_evolution_updates_arc_relationships_and_history() -> None:
    evolution = CharacterEvolution(
        changes=[
            CharacterChange(
                character_id="mara-voss",
                summary="Found the forged letter.",
                arc_state="Knows the letter is forged.",
                relationships={"elias-thorne": "Suspects he forged it.", "ghost": "ignored"},
                revealed=["She wrote the first letter herself.", " "],
            ),
            CharacterChange(character_id="nobody", summary="Not in the cast."),
        ]
    )
    before = cast()
    after = apply_evolution(before, evolution, 3)
    mara = after.character_map()["mara-voss"]
    assert mara.arc_state == "Knows the letter is forged."
    assert mara.relationships == {"elias-thorne": "Suspects he forged it."}
    assert mara.history == [
        "Ep 3: Found the forged letter. Revealed: She wrote the first letter herself."
    ]
    # Characters the episode did not touch, and the input bible, are unchanged.
    assert after.character_map()["june-voss"].history == []
    assert before.character_map()["mara-voss"].history == []


def test_history_is_capped() -> None:
    bible = cast()
    for number in range(1, CHARACTER_HISTORY_LIMIT + 4):
        bible = apply_evolution(
            bible,
            CharacterEvolution(
                changes=[CharacterChange(character_id="elias-thorne", summary=f"Beat {number}.")]
            ),
            number,
        )
    history = bible.character_map()["elias-thorne"].history
    assert len(history) == CHARACTER_HISTORY_LIMIT
    assert history[-1] == f"Ep {CHARACTER_HISTORY_LIMIT + 3}: Beat {CHARACTER_HISTORY_LIMIT + 3}."


def test_demo_evolution_records_who_appears() -> None:
    script = "MARA: Give me the letter.\nELIAS: No.\nNARRATOR: The tide rises."
    ids = [change.character_id for change in demo_evolution(cast(), script).changes]
    assert ids == ["mara-voss", "elias-thorne"]


def test_request_shapes() -> None:
    assert RollbackCharactersRequest(snapshot_id=4).snapshot_id == 4
    assert RerunEpisodeRequest().snapshot_id is None
    edit = EditCharacterRequest(arc_state="Ready to confess.", note="Set up the finale")
    assert edit.secret is None and edit.note == "Set up the finale"
    with pytest.raises(ValueError):
        RollbackCharactersRequest(snapshot_id=0)


@pytest.mark.asyncio
async def test_store_keeps_one_snapshot_per_episode(tmp_path: Path) -> None:
    store = MemoryStore(Settings(data_dir=tmp_path, demo_mode="on"))
    await store.init()
    try:
        bible = cast()
        first = await store.record_character_snapshot(
            DEFAULT_SERIES_ID, bible, kind="episode", episode_id="ep-1", episode_number=1
        )
        bible.characters[0].arc_state = "Rewritten after the script gate."
        again = await store.record_character_snapshot(
            DEFAULT_SERIES_ID,
            bible,
            kind="episode",
            episode_id="ep-1",
            episode_number=1,
            changes=[{"character_id": "mara-voss", "summary": "x"}],
        )
        await store.record_character_snapshot(
            DEFAULT_SERIES_ID, bible, kind="episode", episode_id="ep-2", episode_number=2
        )
        edit = await store.record_character_snapshot(
            DEFAULT_SERIES_ID, bible, kind="edit", note="Edited Mara Voss"
        )

        snapshots = await store.list_character_snapshots(DEFAULT_SERIES_ID)
        assert [item["id"] for item in snapshots] == [again["id"], again["id"] + 1, edit["id"]]
        assert first["id"] not in {item["id"] for item in snapshots}
        assert snapshots[0]["changes"] == [{"character_id": "mara-voss", "summary": "x"}]
        assert (
            snapshots[0]["data"]["characters"][0]["arc_state"]
            == "Rewritten after the script gate."
        )

        going_into_ep2 = await store.snapshot_before_episode(DEFAULT_SERIES_ID, 2)
        assert going_into_ep2 is not None and going_into_ep2["episode_id"] == "ep-1"
        assert await store.snapshot_before_episode(DEFAULT_SERIES_ID, 1) is None
        assert await store.get_character_snapshot("other-series", again["id"]) is None
    finally:
        await store.close()
