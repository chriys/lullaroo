"""Narration assembly: clean joins, even levels, stage places and speaker gaps."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from core.config import Settings
from core.voices import localize_voice
from memory.models import TTSSegment
from tools import assembly
from tools.ffmpeg import ffmpeg_available
from tools.tts import TTSTool

needs_ffmpeg = pytest.mark.skipif(not ffmpeg_available(), reason="ffmpeg not installed")

# Two "voices" recorded very differently: rate, level and padding.
VOICES = {
    "loud": {"rate": 44100, "volume": 2.0, "pad": 0.05},
    "quiet": {"rate": 24000, "volume": 0.6, "pad": 0.6},
}


def _tone(path: Path, *, rate: int, volume: float, pad: float, seconds: float = 0.8) -> None:
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"sine=frequency=330:sample_rate={rate}:duration={seconds}",
            "-af", f"volume={volume},adelay={int(pad * 1000)},apad=pad_dur={pad}",
            "-c:a", "libmp3lame", "-b:a", "96k", str(path),
        ],
        check=True,
    )


def _probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return json.loads(out)["streams"][0]


def _mean_db(path: Path, start: float, end: float, channel: int | None = None) -> float:
    pan = f",pan=mono|c0=c{channel}" if channel is not None else ""
    err = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
            "-af", f"atrim={start}:{end}{pan},volumedetect", "-f", "null", "-",
        ],
        capture_output=True, text=True, check=True,
    ).stderr
    return float(re.search(r"mean_volume:\s*(-?[\d.]+) dB", err).group(1))


def test_gaps_are_longer_when_the_speaker_changes() -> None:
    same = assembly.gap_after(80, scale=1.0, same_speaker=True)
    change = assembly.gap_after(80, scale=1.0, same_speaker=False)
    assert same == assembly.SAME_SPEAKER_GAP and change == assembly.SPEAKER_CHANGE_GAP
    assert assembly.gap_after(1500, scale=1.0, same_speaker=False) == 1.5  # script wins
    assert assembly.gap_after(9000, scale=1.0, same_speaker=False) == assembly.MAX_GAP


def test_characters_get_fixed_places_and_the_narrator_stays_centred() -> None:
    places = assembly.stage_positions(
        ["NARRATOR", "MARA", "NARRATOR", "LEO", "MARA"],
        narrator_names={"NARRATOR"}, centred=False,
    )
    assert places["NARRATOR"] == 0.0
    assert places["MARA"] < 0 < places["LEO"]
    solo = assembly.stage_positions(["MARA", "LEO"], narrator_names=set(), centred=True)
    assert set(solo.values()) == {0.0}


def test_french_series_use_french_google_voices() -> None:
    voice = "en-US-Chirp3-HD-Charon"
    assert localize_voice("google_chirp3", voice, "fr") == "fr-FR-Chirp3-HD-Charon"
    assert localize_voice("google_chirp3", voice, "en") == voice
    assert localize_voice("elevenlabs", "JBFqnCBsd6RMkjVDRZzb", "fr") == "JBFqnCBsd6RMkjVDRZzb"


@needs_ffmpeg
async def test_track_is_smooth_even_and_staged(tmp_path: Path) -> None:
    tool = TTSTool(Settings(_env_file=None, elevenlabs_api_key="test", data_dir=tmp_path))

    async def fake_speak(provider, text, voice, out_path, direction, style=None, **_context):
        _tone(out_path, **VOICES["quiet" if "answers" in text else "loud"])

    tool._speak = fake_speak  # type: ignore[method-assign]
    segments = [
        TTSSegment(speaker="MARA", voice="JBFqnCBsd6RMkjVDRZzb", text="First line.", pause_after_ms=80),
        TTSSegment(speaker="MARA", voice="JBFqnCBsd6RMkjVDRZzb", text="She keeps talking.", pause_after_ms=80),
        TTSSegment(speaker="LEO", voice="pNInz6obpgDQGcFmaJgB", text="He answers.", pause_after_ms=80),
    ]
    result = await tool.synthesize(
        title="t", segments=segments, episode_dir=tmp_path / "ep", provider="elevenlabs"
    )

    stream = _probe(result.audio_path)
    assert stream["sample_rate"] == "44100" and stream["channels"] == 2

    first, second, third = result.segments
    # Provider padding is trimmed: each line lasts about as long as its speech.
    assert all(0.6 < seg["duration"] < 1.0 for seg in result.segments)
    same_gap = second["start"] - first["end"]
    change_gap = third["start"] - second["end"]
    assert same_gap == pytest.approx(assembly.SAME_SPEAKER_GAP, abs=0.02)
    assert change_gap == pytest.approx(assembly.SPEAKER_CHANGE_GAP, abs=0.02)

    # A 10 dB difference at the source is levelled out between voices.
    mara = _mean_db(result.audio_path, first["start"] + 0.1, first["end"] - 0.1)
    leo = _mean_db(result.audio_path, third["start"] + 0.1, third["end"] - 0.1)
    assert abs(mara - leo) < 3.0

    # Mara sits left of centre, Leo right.
    assert first["pan"] < 0 < third["pan"]
    left = _mean_db(result.audio_path, first["start"] + 0.1, first["end"] - 0.1, channel=0)
    right = _mean_db(result.audio_path, first["start"] + 0.1, first["end"] - 0.1, channel=1)
    assert left > right + 2
    assert not (tmp_path / "ep" / "audio" / "_work").exists()
