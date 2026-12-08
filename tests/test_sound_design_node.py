"""End-to-end sound-design node with a fake sidecar and real ffmpeg."""

from __future__ import annotations

import asyncio
import io
import shutil
import wave
from types import SimpleNamespace

import httpx
import pytest

from core.config import Settings
from graph import nodes
from memory.models import EpisodeBrief, SeriesBible
from tools.artifacts import ArtifactStore
from tools.sfx import SFXTool

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg/ffprobe required",
)

SCRIPT = """# The Light

## COLD OPEN
[SCENE 1 — INT. LIGHTHOUSE — NIGHT]
(SFX: wind rattles the shutters)
NARRATOR: The light sweeps the water.
MARA: Did you hear that?

[SCENE 2 — EXT. CLIFF — DAWN]
(SFX: a gull cries once)
NARRATOR: Morning arrives.
"""

SEGMENTS = [
    {"id": 1, "text": "The light sweeps the water.", "start": 0.0, "end": 2.0, "duration": 2.0},
    {"id": 2, "text": "Did you hear that?", "start": 2.2, "end": 4.0, "duration": 1.8},
    {"id": 3, "text": "Morning arrives.", "start": 5.0, "end": 8.0, "duration": 3.0},
]


def wav_bytes(seconds: float = 1.0, rate: int = 44_100) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x10\x00" * int(rate * seconds) * 2)
    return buffer.getvalue()


async def test_sound_design_generates_and_mixes(tmp_path) -> None:
    settings = Settings(
        data_dir=tmp_path,
        sfx_enabled=True,
        sfx_sidecar_url="http://sfx.test",
        sfx_max_ambience_beds=2,
    )
    settings.ensure_dirs()
    artifacts = ArtifactStore(settings.episodes_dir)
    episode_id = "ep-test1234"
    episode_dir = artifacts.episode_dir(episode_id)
    (episode_dir / "audio").mkdir(parents=True, exist_ok=True)

    narration = episode_dir / "audio" / "narration.mp3"
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=24000:duration=8",
        "-ac", "1", "-c:a", "libmp3lame", "-b:a", "128k", str(narration),
    )
    await process.communicate()
    assert process.returncode == 0
    shutil.copy2(narration, episode_dir / "audio" / "episode.mp3")

    blob = wav_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=blob, headers={"content-type": "audio/wav"})

    runtime = SimpleNamespace(
        settings=settings,
        artifacts=artifacts,
        sfx=SFXTool(settings, transport=httpx.MockTransport(handler)),
    )
    state = {
        "episode_id": episode_id,
        "series_id": "series-1",
        "series_bible": SeriesBible(
            title="The Light",
            voice_signature="rain under everything, a bell through water",
            genre="Gothic",
            tone="salt-bitten",
        ).model_dump(),
        "brief": EpisodeBrief(formula="Gothic", goal="Test the sound", tone="salt").model_dump(),
        "polished_script": SCRIPT,
        "tts_segments": SEGMENTS,
        "narration_path": "audio/narration.mp3",
        "audio_path": "audio/episode.mp3",
        "audio_duration": 8.0,
        "sfx_take": 0,
    }

    result = await nodes.sound_design(state, runtime)

    assert result["sfx_available"] is True
    assert result["audio_path"] == "audio/episode.mp3"
    assert len(result["sfx_assets"]) >= 1
    assert (episode_dir / "audio" / "sfx" / "plan.json").is_file()
    assert (episode_dir / "audio" / "sfx" / "manifest.json").is_file()
    assert (episode_dir / "audio" / "episode.mp3").is_file()
    assert result["audio_duration"] > 7.0
    await runtime.sfx.close()


async def test_sound_design_disabled_keeps_narration(tmp_path) -> None:
    settings = Settings(data_dir=tmp_path, sfx_enabled=False)
    settings.ensure_dirs()
    artifacts = ArtifactStore(settings.episodes_dir)
    episode_id = "ep-test5678"
    artifacts.episode_dir(episode_id)
    runtime = SimpleNamespace(
        settings=settings,
        artifacts=artifacts,
        sfx=SFXTool(settings),
    )
    state = {
        "episode_id": episode_id,
        "series_id": "series-1",
        "series_bible": SeriesBible(
            title="The Light",
            voice_signature="rain under everything",
            genre="Gothic",
            tone="salt-bitten",
        ).model_dump(),
        "brief": EpisodeBrief(formula="Gothic", goal="Test", tone="salt").model_dump(),
        "polished_script": SCRIPT,
        "tts_segments": SEGMENTS,
        "narration_path": "audio/narration.mp3",
        "audio_path": "audio/episode.mp3",
        "audio_duration": 8.0,
    }

    result = await nodes.sound_design(state, runtime)
    assert result["sfx_available"] is False
    assert result["sfx_assets"] == []
    assert (artifacts.episode_dir(episode_id) / "audio" / "sfx" / "manifest.json").is_file()
    await runtime.sfx.close()
