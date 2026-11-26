"""Ken Burns video assembly with ffmpeg.

Each still becomes a slow camera move (zoom or lateral pan).  Clips are joined
with cross-fades, colour-graded, and muxed with the narration track.  The
opening title card is produced by :mod:`tools.images`, so no ffmpeg text filter
is required.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.config import Settings
from core.logging import get_logger
from tools.ffmpeg import FFmpegError, ffmpeg_available, probe_duration, run_ffmpeg
from tools.images import SceneImage

logger = get_logger("lullaroo.video")


class VideoUnavailable(RuntimeError):
    pass


@dataclass
class VideoResult:
    path: Path
    duration: float
    note: str = ""


def _clip_chain(index: int, motion: str, *, frames: int, settings: Settings) -> str:
    width, height = settings.video_width, settings.video_height
    zoom = settings.ken_burns_zoom
    delta = max(zoom - 1.0, 0.02)
    center_x = "iw/2-(iw/zoom/2)"
    center_y = "ih/2-(ih/zoom/2)"
    if motion == "zoom_out":
        z = f"max({zoom:.4f}-{delta:.4f}*on/{frames},1.0)"
        x, y = center_x, center_y
    elif motion == "pan_left":
        z = f"{min(zoom, 1.08):.4f}"
        x, y = f"(iw-iw/zoom)*(1-on/{frames})", center_y
    elif motion == "pan_right":
        z = f"{min(zoom, 1.08):.4f}"
        x, y = f"(iw-iw/zoom)*on/{frames}", center_y
    else:  # zoom_in
        z = f"min(1.0+{delta:.4f}*on/{frames},{zoom:.4f})"
        x, y = center_x, center_y
    pre = (
        f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
        f"crop={width * 2}:{height * 2}"
    )
    zoompan = (
        f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={width}x{height}:fps={settings.video_fps}"
    )
    return f"{pre},{zoompan},setsar=1,format=yuv420p"


def _build_filter(
    images: list[SceneImage],
    *,
    durations: list[float],
    frames: list[int],
    settings: Settings,
) -> tuple[str, float]:
    parts: list[str] = []
    for index, image in enumerate(images):
        parts.append(
            f"[{index}:v]{_clip_chain(index, image.motion, frames=frames[index], settings=settings)}[v{index}]"
        )

    xfade = settings.xfade_seconds if len(images) > 1 else 0.0
    if len(images) > 1:
        previous = "v0"
        previous_length = durations[0]
        for index in range(1, len(images)):
            out_label = f"x{index}"
            offset = max(previous_length - xfade, 0.0)
            parts.append(
                f"[{previous}][v{index}]xfade=transition=fade:duration={xfade:.3f}:offset={offset:.3f}[{out_label}]"
            )
            previous = out_label
            previous_length = previous_length + durations[index] - xfade
        final_label = previous
    else:
        final_label = "v0"
    total = sum(durations) - max(0, len(images) - 1) * xfade

    fade_start = max(0.0, total - 1.0)
    post = (
        "eq=contrast=1.035:saturation=1.05,"
        f"fade=t=out:st={fade_start:.3f}:d=1.0"
    )
    parts.append(f"[{final_label}]{post}[vout]")
    return ";".join(parts), total


def _allocate_durations(
    images: list[SceneImage], *, audio_duration: float, xfade: float
) -> list[float]:
    count = len(images)
    target_total = audio_duration + 0.8
    min_clip = xfade * 2 + 1.0 if count > 1 else 1.0
    required = target_total + (count - 1) * xfade
    if min_clip * count > required:
        min_clip = required / count
    remaining = max(0.0, required - min_clip * count)
    weights = [max(0.05, image.weight) for image in images]
    total_weight = sum(weights) or 1.0
    return [min_clip + remaining * weight / total_weight for weight in weights]


class VideoTool:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def available(self) -> bool:
        return ffmpeg_available()

    async def render(
        self,
        *,
        images: list[SceneImage],
        audio_path: Path,
        out_path: Path,
    ) -> VideoResult:
        if not self.available:
            raise VideoUnavailable("ffmpeg and ffprobe are required for video assembly")
        if not images:
            raise VideoUnavailable("No scene images were generated")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        audio_duration = await probe_duration(audio_path)
        if audio_duration <= 0:
            raise VideoUnavailable("Narration track has no measurable duration")

        count = len(images)
        xfade = self.settings.xfade_seconds if count > 1 else 0.0
        durations = _allocate_durations(images, audio_duration=audio_duration, xfade=xfade)
        frames = [max(2, round(duration * self.settings.video_fps)) for duration in durations]

        filter_complex, total = _build_filter(
            images, durations=durations, frames=frames, settings=self.settings
        )

        input_args: list[str] = []
        for image, duration in zip(images, durations, strict=False):
            # Pin the image demuxer to the output frame rate.  Without this the
            # default 25 fps input is re-timed by zoompan's fps option, which
            # silently shrinks long clips and breaks the xfade offsets.
            input_args.extend(
                [
                    "-loop",
                    "1",
                    "-framerate",
                    str(self.settings.video_fps),
                    "-t",
                    f"{duration:.3f}",
                    "-i",
                    str(image.path),
                ]
            )
        audio_index = len(images)
        input_args.extend(["-i", str(audio_path)])

        fade_out_start = max(0.0, audio_duration - 1.4)
        audio_filter = f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_start:.3f}:d=1.4"

        args = [
            *input_args,
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            f"{audio_index}:a",
            "-filter:a",
            audio_filter,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            "-shortest",
            "-r",
            str(self.settings.video_fps),
            str(out_path),
        ]

        logger.info(
            "rendering video: %d scenes, %.1fs, %dx%d",
            count,
            total,
            self.settings.video_width,
            self.settings.video_height,
        )
        try:
            await run_ffmpeg(args, timeout=1800)
        except FFmpegError as exc:
            logger.error("video render failed: %s", exc)
            raise

        duration = await probe_duration(out_path)
        logger.info("video ready: %s (%.1fs)", out_path.name, duration)
        return VideoResult(path=out_path, duration=duration)
