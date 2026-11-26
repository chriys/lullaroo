"""Thin async wrappers around ffmpeg / ffprobe."""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path

from core.logging import get_logger

logger = get_logger("lullaroo.ffmpeg")


class FFmpegError(RuntimeError):
    pass


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


async def run_ffmpeg(args: list[str], *, timeout: float = 600.0) -> None:
    if shutil.which("ffmpeg") is None:
        raise FFmpegError("ffmpeg is not installed or not on PATH")
    process = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except TimeoutError as exc:
        process.kill()
        await process.wait()
        raise FFmpegError(f"ffmpeg timed out after {timeout}s") from exc
    if process.returncode != 0:
        message = stderr.decode("utf-8", "replace")[-2000:]
        logger.error("ffmpeg failed: %s", message)
        raise FFmpegError(message or f"ffmpeg exited with {process.returncode}")


async def probe_duration(path: Path | str) -> float:
    if shutil.which("ffprobe") is None:
        raise FFmpegError("ffprobe is not installed")
    process = await asyncio.create_subprocess_exec(
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    if process.returncode != 0:
        raise FFmpegError(stderr.decode("utf-8", "replace")[-1000:])
    data = json.loads(stdout.decode("utf-8", "replace") or "{}")
    duration = data.get("format", {}).get("duration")
    if duration is not None:
        return float(duration)
    for stream in data.get("streams", []):
        if stream.get("duration"):
            return float(stream["duration"])
    return 0.0


async def write_silence(path: Path, seconds: float, *, sample_rate: int = 24000) -> None:
    await run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r={sample_rate}:cl=mono",
            "-t",
            f"{max(seconds, 0.05):.3f}",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "64k",
            str(path),
        ]
    )


def find_title_font(preferred: str | None) -> Path | None:
    candidates = [
        preferred,
        "/System/Library/Fonts/Supplemental/Baskerville.ttc",
        "/System/Library/Fonts/Supplemental/Didot.ttc",
        "/System/Library/Fonts/Supplemental/Georgia.ttf",
        "/Library/Fonts/Georgia.ttf",
        "/System/Library/Fonts/NewYork.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
        "/usr/share/fonts/TTF/DejaVuSerif.ttf",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None
