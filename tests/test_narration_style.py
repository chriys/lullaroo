"""Narration styles: documentary, theatrical and intimate."""

from __future__ import annotations

from pathlib import Path

import pytest

from api.schemas import CreateEpisodeRequest
from core.config import Settings
from core.voices import (
    DEFAULT_NARRATION_STYLE,
    NARRATION_STYLES,
    elevenlabs_performance,
    elevenlabs_speed,
    google_audio_config,
    narration_style,
    public_tts_config,
)
from memory.models import NARRATION_STYLE_IDS, EpisodeBrief
from tools.tts import TTSTool


def test_three_styles_with_documentary_default() -> None:
    assert tuple(NARRATION_STYLES) == NARRATION_STYLE_IDS
    assert NARRATION_STYLE_IDS == ("documentary", "theatrical", "intimate")
    assert DEFAULT_NARRATION_STYLE == "documentary"


def test_unknown_style_falls_back_to_documentary() -> None:
    assert narration_style(None).id == "documentary"
    assert narration_style("opera").id == "documentary"


def test_documentary_keeps_the_original_settings() -> None:
    assert elevenlabs_performance("neutral", "documentary") == elevenlabs_performance("neutral")
    assert elevenlabs_performance("neutral")["stability"] == 0.55
    assert elevenlabs_speed(1.0, "documentary") == 1.0
    assert google_audio_config("neutral", 1.0, "documentary")["volumeGainDb"] == 0.0


def test_theatrical_is_more_expressive_and_intimate_is_quieter() -> None:
    base = elevenlabs_performance("neutral", "documentary")
    theatrical = elevenlabs_performance("neutral", "theatrical")
    intimate = elevenlabs_performance("neutral", "intimate")
    assert theatrical["stability"] < base["stability"] < intimate["stability"]
    assert theatrical["style"] > base["style"] > intimate["style"]
    assert elevenlabs_speed(1.0, "intimate") < elevenlabs_speed(1.0, "documentary")
    quiet = google_audio_config("neutral", 1.0, "intimate")
    loud = google_audio_config("neutral", 1.0, "theatrical")
    assert quiet["volumeGainDb"] < 0 < loud["volumeGainDb"]
    assert quiet["speakingRate"] < 1.0


def test_settings_stay_inside_provider_limits() -> None:
    for style in NARRATION_STYLE_IDS:
        for emotion in ("furious", "whispered", "neutral"):
            settings = elevenlabs_performance(emotion, style)
            assert 0.0 <= settings["stability"] <= 1.0
            assert 0.0 <= settings["style"] <= 1.0
        assert 0.7 <= elevenlabs_speed(2.0, style) <= 1.2
        assert 0.7 <= elevenlabs_speed(0.1, style) <= 1.2


def test_brief_and_request_default_to_documentary() -> None:
    brief = EpisodeBrief(formula="Romance mystery", goal="Land the cliffhanger.")
    assert brief.narration_style == "documentary"
    request = CreateEpisodeRequest(
        formula="Romance mystery", goal="Land the cliffhanger.", narration_style="intimate"
    )
    assert request.narration_style == "intimate"
    with pytest.raises(ValueError):
        CreateEpisodeRequest(
            formula="Romance mystery", goal="Land the cliffhanger.", narration_style="opera"
        )


def test_config_lists_the_styles_for_the_ui() -> None:
    config = public_tts_config(Settings())
    assert config["default_narration_style"] == "documentary"
    assert [item["id"] for item in config["narration_styles"]] == list(NARRATION_STYLE_IDS)
    assert all(item["label"] and item["description"] for item in config["narration_styles"])


async def test_renderer_sends_the_style_to_elevenlabs(tmp_path: Path) -> None:
    tool = TTSTool(
        Settings(
            _env_file=None, elevenlabs_api_key="test", elevenlabs_model="eleven_multilingual_v2"
        )
    )
    sent: list[dict] = []

    async def fake_post(url: str, *, headers: dict, payload: dict, params=None) -> bytes:
        sent.append(payload)
        return b"audio"

    tool._post = fake_post  # type: ignore[method-assign]
    await tool._speak("elevenlabs", "Hello.", "voice", tmp_path / "a.mp3", "", "theatrical")
    await tool._speak("elevenlabs", "Hello.", "voice", tmp_path / "b.mp3", "", "intimate")
    theatrical, intimate = (payload["voice_settings"] for payload in sent)
    assert theatrical == {
        **elevenlabs_performance("neutral", "theatrical"),
        "speed": elevenlabs_speed(1.0, "theatrical"),
    }
    assert intimate["speed"] < theatrical["speed"]
    assert intimate["stability"] > theatrical["stability"]


async def test_eleven_v3_keeps_the_natural_stability(tmp_path: Path) -> None:
    tool = TTSTool(Settings(_env_file=None, elevenlabs_api_key="test", elevenlabs_model="eleven_v3"))
    sent: list[dict] = []

    async def fake_post(url: str, *, headers: dict, payload: dict, params=None) -> bytes:
        sent.append(payload)
        return b"audio"

    tool._post = fake_post  # type: ignore[method-assign]
    for style in ("theatrical", "intimate", "documentary"):
        await tool._speak("elevenlabs", "Hello.", "voice", tmp_path / f"{style}.mp3", "furious", style)
    assert {payload["voice_settings"]["stability"] for payload in sent} == {0.5}
    assert all("previous_text" not in payload for payload in sent)  # v3 refuses it
