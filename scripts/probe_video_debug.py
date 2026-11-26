"""Diagnose video duration allocation (temporary, not shipped)."""

from __future__ import annotations

import asyncio
import subprocess
import tempfile
from pathlib import Path

from core.config import Settings
from memory.models import SceneVisual
from tools.ffmpeg import probe_duration, write_silence
from tools.images import ImageTool, SceneImage, create_title_card
from tools.video import VideoTool, _allocate_durations


async def main() -> None:
    root = Path(tempfile.mkdtemp(prefix="lullaroo-video-"))
    settings = Settings(
        data_dir=root,
        demo_mode="on",
        video_width=1280,
        video_height=720,
        video_fps=30,
        xfade_seconds=0.6,
    )
    settings.ensure_dirs()
    episode_dir = settings.episodes_dir / "ep-probe"
    episode_dir.mkdir(parents=True)
    scenes = [
        SceneVisual(id=1, title="The causeway", prompt="a flooded causeway at night", motion="zoom_in"),
        SceneVisual(id=2, title="The house", prompt="a gothic stone house in fog", motion="pan_right"),
        SceneVisual(id=3, title="The bell", prompt="an underwater brass bell", motion="zoom_out"),
        SceneVisual(id=4, title="The letter", prompt="a wet letter on a table", motion="zoom_in"),
        SceneVisual(id=5, title="The tide", prompt="black water at the seawall", motion="pan_right"),
    ]
    result = await ImageTool(settings).generate(
        scenes=scenes, mood="gothic romance", episode_dir=episode_dir
    )
    card = create_title_card(
        series_title="The Salt House",
        episode_title="What the Tide Returns",
        tone="Dark romantic suspense",
        mood="gothic romance",
        out_path=episode_dir / "images" / "title-card.jpg",
    )
    images = list(result.images)
    if card:
        images.insert(
            0, SceneImage(id=0, title="Title", prompt="", motion="zoom_in", path=card, weight=0.32)
        )
    audio = episode_dir / "audio" / "episode.mp3"
    audio.parent.mkdir(parents=True, exist_ok=True)
    await write_silence(audio, 152.8)
    print("audio duration:", await probe_duration(audio))
    durations = _allocate_durations(images, audio_duration=152.8, xfade=settings.xfade_seconds)
    print("allocated:", [round(item, 2) for item in durations], "sum", round(sum(durations), 2))

    single = episode_dir / "video" / "single.mp4"
    single.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg",
        "-y",
        "-loop",
        "1",
        "-t",
        "20",
        "-i",
        str(images[0].path),
        "-vf",
        (
            "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,"
            "zoompan=z='min(1.0+0.12*on/240,1.12)':x='iw/2-(iw/zoom/2)':"
            "y='ih/2-(ih/zoom/2)':d=1:s=640x360:fps=12,setsar=1,format=yuv420p"
        ),
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-t",
        "20",
        str(single),
    ]
    completed = subprocess.run(command, capture_output=True, text=True)
    print("single rc:", completed.returncode, "stderr tail:", completed.stderr[-800:])
    if single.exists():
        print("single duration:", await probe_duration(single))

    rendered = await VideoTool(settings).render(
        images=images,
        audio_path=audio,
        out_path=episode_dir / "video" / "episode.mp4",
    )
    print("final video:", round(rendered.duration, 2), "path", rendered.path)


asyncio.run(main())
