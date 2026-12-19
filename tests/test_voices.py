"""Narration provider catalog, casting and performance direction."""

from __future__ import annotations

import pytest

from core.config import Settings
from core.voices import (
    PROVIDERS,
    archetype_for,
    default_narrator_voice,
    elevenlabs_script,
    emotion_for,
    google_audio_config,
    public_tts_config,
    resolve_cast,
    resolve_character_voice,
)
from memory.models import VOICE_ARCHETYPES, Character


def characters() -> list[Character]:
    return [
        Character(id="mara-voss", name="Mara Voss", role="lead", voice="smoky-female"),
        Character(id="elias-thorne", name="Elias Thorne", role="co-lead", voice="crisp-male"),
        Character(id="june-voss", name="June Voss", role="guest", voice="warm-female"),
    ]


def test_every_archetype_casts_in_every_provider() -> None:
    for provider in PROVIDERS.values():
        voice_ids = {voice.id for voice in provider.voices}
        assert provider.default_voice in voice_ids
        for archetype in VOICE_ARCHETYPES:
            voice = resolve_character_voice(provider.id, archetype)
            assert voice in voice_ids


def test_director_overrides_win_and_cast_is_distinct() -> None:
    cast = resolve_cast(
        "elevenlabs",
        characters(),
        {
            "NARRATOR": "21m00Tcm4TlvDq8ikWAM",
            "mara-voss": "XB0fDUnXU5powFXDhCwa",
        },
    )
    assert cast["NARRATOR"] == "21m00Tcm4TlvDq8ikWAM"
    assert cast["MARA VOSS"] == "XB0fDUnXU5powFXDhCwa"
    character_voices = [cast["MARA VOSS"], cast["ELIAS THORNE"], cast["JUNE VOSS"]]
    assert len(set(character_voices)) == 3


def test_single_narrator_casts_one_voice_for_every_role() -> None:
    narrator = "21m00Tcm4TlvDq8ikWAM"
    cast = resolve_cast(
        "elevenlabs",
        characters(),
        {"NARRATOR": narrator, "mara-voss": "XB0fDUnXU5powFXDhCwa"},
        single_narrator=True,
    )
    assert cast["NARRATOR"] == narrator
    assert cast["MARA VOSS"] == narrator
    assert cast["mara-voss"] == narrator
    assert set(cast.values()) == {narrator}


def test_single_narrator_normalizer_forces_the_narrator_voice() -> None:
    from agents.tts_utils import normalize_tts_script
    from memory.models import CharacterBible, TTSScript, TTSSegment

    bible = CharacterBible(characters=characters())
    narrator = "en-US-Chirp3-HD-Aoede"
    script = TTSScript(
        title="Test",
        segments=[
            TTSSegment(
                speaker="MARA",
                voice="en-US-Chirp3-HD-Despina",
                text="Don't go back.",
            ),
            TTSSegment(speaker="NARRATOR", voice="wrong", text="The tide came in."),
        ],
    )
    normalized = normalize_tts_script(
        script,
        bible,
        provider="google_chirp3",
        voice_map={
            "NARRATOR": narrator,
            "mara-voss": "en-US-Chirp3-HD-Despina",
        },
        single_narrator=True,
    )
    assert {segment.voice for segment in normalized.segments} == {narrator}
    assert normalized.segments[0].speaker == "MARA"


def test_single_narrator_renderer_keeps_the_director_voice() -> None:
    from memory.models import TTSSegment
    from tools.tts import _segment_voice

    chosen = "21m00Tcm4TlvDq8ikWAM"
    fallback = "JBFqnCBsd6RMkjVDRZzb"
    segment = TTSSegment(speaker="MARA", voice=chosen, text="Go.")
    assert _segment_voice("elevenlabs", segment, fallback, True) == chosen
    broken = TTSSegment(speaker="MARA", voice="not-a-voice", text="Go.")
    assert _segment_voice("elevenlabs", broken, fallback, True) == fallback


def test_chirp_audio_config_never_sends_pitch() -> None:
    # Chirp 3 HD rejects ``pitch`` with HTTP 400 ("This voice does not support
    # pitch parameters"), which used to silence most of the narration.
    for emotion in (
        "neutral",
        "furious",
        "fearful",
        "sorrowful",
        "urgent",
        "whispered",
        "amused",
        "tender",
        "wistful",
        "commanding",
    ):
        config = google_audio_config(emotion)
        assert "pitch" not in config
        assert config["speakingRate"] > 0
        assert config["volumeGainDb"] <= 3


def test_legacy_openai_voice_names_map_to_archetypes() -> None:
    assert archetype_for("onyx") == "deep-male"
    assert archetype_for("nova") == "bright-female"
    assert archetype_for("unknown") == "neutral"


def test_performance_direction_shapes_each_provider() -> None:
    assert emotion_for("whispered, afraid, close") == "whispered"
    assert emotion_for("cold, clipped fury") == "furious"
    assert elevenlabs_script("Come back.", "whispered", "eleven_v3").startswith("[whispers]")
    assert elevenlabs_script("Come back.", "whispered", "eleven_multilingual_v2") == "Come back."

    whisper = google_audio_config("whispered")
    fury = google_audio_config("furious")
    assert whisper["volumeGainDb"] < fury["volumeGainDb"]
    assert whisper["speakingRate"] < google_audio_config("urgent")["speakingRate"]


def test_public_config_exposes_both_providers_and_availability() -> None:
    config = public_tts_config(Settings(elevenlabs_api_key="test"))
    assert config["default_provider"] == "elevenlabs"
    providers = {item["id"]: item for item in config["providers"]}
    assert set(providers) == {"elevenlabs", "google_chirp3"}
    assert providers["elevenlabs"]["available"] is True
    assert providers["google_chirp3"]["available"] is False
    assert len(providers["google_chirp3"]["voices"]) == 30
    assert default_narrator_voice("google_chirp3").startswith("en-US-Chirp3-HD-")


@pytest.mark.asyncio
async def test_elevenlabs_request_carries_performance(tmp_path) -> None:
    from tools.tts import TTSTool

    settings = Settings(elevenlabs_api_key="test", elevenlabs_model="eleven_v3")
    tool = TTSTool(settings)
    captured: dict = {}

    async def fake_post(url, *, headers, payload, params=None):
        captured.update(url=url, headers=headers, payload=payload, params=params)
        return b"mp3-bytes"

    tool._post = fake_post  # type: ignore[method-assign]
    out = tmp_path / "line.mp3"
    await tool._elevenlabs_speech("Come back.", "XB0fDUnXU5powFXDhCwa", out, "whispered, afraid")
    assert out.read_bytes() == b"mp3-bytes"
    assert captured["url"].endswith("/text-to-speech/XB0fDUnXU5powFXDhCwa")
    assert captured["payload"]["text"].startswith("[whispers]")
    assert captured["payload"]["voice_settings"]["style"] < 0.4  # steady narration
    assert captured["headers"]["xi-api-key"] == "test"


@pytest.mark.asyncio
async def test_chirp_request_translates_emotion_to_audio_config(tmp_path) -> None:
    import base64
    import json

    from tools.tts import TTSTool

    settings = Settings(google_tts_api_key="test-key")
    tool = TTSTool(settings)
    captured: dict = {}

    async def fake_post(url, *, headers, payload, params=None):
        captured.update(url=url, headers=headers, payload=payload, params=params)
        return json.dumps({"audioContent": base64.b64encode(b"mp3").decode()}).encode()

    tool._post = fake_post  # type: ignore[method-assign]
    out = tmp_path / "line.mp3"
    await tool._google_speech(
        "Come back.", "en-US-Chirp3-HD-Achernar", out, "whispered, afraid"
    )
    assert out.read_bytes() == b"mp3"
    assert captured["url"].endswith("/text:synthesize")
    assert captured["payload"]["voice"]["name"] == "en-US-Chirp3-HD-Achernar"
    assert captured["payload"]["audioConfig"]["volumeGainDb"] < 0
    assert "pitch" not in captured["payload"]["audioConfig"]
    assert captured["headers"]["X-Goog-Api-Key"] == "test-key"


def test_normalizer_keeps_the_director_cast() -> None:
    from agents.tts_utils import normalize_tts_script
    from memory.models import CharacterBible, TTSScript, TTSSegment

    bible = CharacterBible(characters=characters())
    voice_map = resolve_cast(
        "google_chirp3",
        bible.characters,
        {
            "NARRATOR": "en-US-Chirp3-HD-Aoede",
            "mara-voss": "en-US-Chirp3-HD-Despina",
        },
    )
    script = TTSScript(
        title="Test",
        segments=[
            TTSSegment(speaker="MARA", voice="wrong", text="Don't go back."),
            TTSSegment(speaker="NARRATOR", voice="wrong", text="The tide came in."),
        ],
    )
    normalized = normalize_tts_script(
        script, bible, provider="google_chirp3", voice_map=voice_map
    )
    assert normalized.segments[0].voice == "en-US-Chirp3-HD-Despina"
    assert normalized.segments[1].voice == "en-US-Chirp3-HD-Aoede"
