import asyncio
import tempfile
from pathlib import Path

from core.config import Settings
from memory.models import SceneVisual
from tools.ffmpeg import write_silence
from tools.images import ImageTool, SceneImage, create_title_card
from tools.video import VideoTool


async def main() -> None:
    root = Path(tempfile.mkdtemp())
    settings = Settings(
        data_dir=root,
        demo_mode="on",
        video_width=640,
        video_height=360,
        video_fps=12,
        xfade_seconds=0.5,
    )
    settings.ensure_dirs()
    episode_dir = settings.episodes_dir / "ep-probe"
    episode_dir.mkdir(parents=True)
    scenes = [
        SceneVisual(id=1, title="The causeway", prompt="a flooded causeway at night", motion="zoom_in"),
        SceneVisual(id=2, title="The house", prompt="a gothic stone house in fog", motion="pan_right"),
        SceneVisual(id=3, title="The bell", prompt="an underwater brass bell", motion="zoom_out"),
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
            0,
            SceneImage(
                id=0, title="Title", prompt="", motion="zoom_in", path=card, weight=0.32
            ),
        )
    audio = episode_dir / "audio" / "episode.mp3"
    audio.parent.mkdir(parents=True, exist_ok=True)
    await write_silence(audio, 8.0)
    rendered = await VideoTool(settings).render(
        images=images,
        audio_path=audio,
        out_path=episode_dir / "video" / "episode.mp4",
    )
    print("card:", card)
    print("images:", [img.path.stat().st_size for img in images])
    print("video:", rendered.path, round(rendered.duration, 2), rendered.path.stat().st_size)
    print("note:", result.note)


asyncio.run(main())
