"""Lullaroo renders every episode with one narrator voice."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from api.routes import _narrator_cast
from api.schemas import CreateEpisodeRequest
from core.voices import default_narrator_voice
from memory.models import EpisodeBrief


def brief(**overrides: object) -> EpisodeBrief:
    base: dict[str, object] = {"formula": "Romance mystery", "goal": "Land the cliffhanger."}
    base.update(overrides)
    return EpisodeBrief.model_validate(base)


def test_new_briefs_are_single_narrator() -> None:
    assert brief().single_narrator is True


def test_old_multi_voice_briefs_load_as_single_narrator() -> None:
    narrator = default_narrator_voice("elevenlabs")
    loaded = brief(
        single_narrator=False,
        voice_cast={"NARRATOR": narrator, "mara-voss": "XB0fDUnXU5powFXDhCwa"},
    )
    assert loaded.single_narrator is True
    assert loaded.voice_cast == {"NARRATOR": narrator}


def test_brief_without_narrator_pick_keeps_an_empty_cast() -> None:
    assert brief(voice_cast={"mara-voss": "XB0fDUnXU5powFXDhCwa"}).voice_cast == {}


def test_request_takes_one_narrator_voice() -> None:
    request = CreateEpisodeRequest(
        formula="Romance mystery", goal="Land the cliffhanger.", narrator_voice="abc"
    )
    assert request.narrator_voice == "abc"
    assert "voice_cast" not in CreateEpisodeRequest.model_fields
    assert "single_narrator" not in CreateEpisodeRequest.model_fields


def test_narrator_cast_validates_the_voice() -> None:
    narrator = default_narrator_voice("elevenlabs")
    assert _narrator_cast("elevenlabs", f"  {narrator} ") == {"NARRATOR": narrator}
    assert _narrator_cast("elevenlabs", None) == {}
    with pytest.raises(HTTPException) as error:
        _narrator_cast("elevenlabs", "not-a-real-voice")
    assert error.value.status_code == 400
