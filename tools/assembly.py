"""Turn separately rendered lines into one smooth, radio-drama narration track.

Each line comes back from the voice provider as its own clip, with its own
sample rate, leading/trailing silence and level.  Gluing those clips together
as they are gives the jumpy, clicky result of the first versions.  Here every
clip goes through the same steps before the track is built:

1. **Condition** — decode to one format (44.1 kHz), trim the provider's
   silence at both ends, and fade the edges a few milliseconds so no clip
   starts or stops on a click.
2. **Level** — measure each clip; every *voice* gets one gain that brings it
   to the same loudness as the others, so a whisper stays a whisper but one
   character is not louder than the next.
3. **Place** — each character gets a fixed, subtle position in the stereo
   field (the narrator stays centred), like actors around a radio mic.
4. **Space** — gaps come from the script's pauses, with a floor that is
   longer when the speaker changes than when the same voice carries on.
5. **Join** — all clips share one PCM format, so they join sample-exactly,
   and the track is loudness-normalised and encoded once.
"""

from __future__ import annotations

import asyncio
import math
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from core.logging import get_logger
from tools.ffmpeg import FFmpegError, probe_duration, run_ffmpeg

logger = get_logger("lullaroo.assembly")

SAMPLE_RATE = 44_100
TARGET_MEAN_DB = -20.0
MAX_BOOST_DB = 9.0
MAX_CUT_DB = 9.0
# Gaps (seconds)
CHUNK_GAP = 0.16  # between pieces of one long line
ANNOUNCE_GAP = 0.22  # the narrator's "Mara." and Mara's line
SAME_SPEAKER_GAP = 0.28  # the same voice carrying on
SPEAKER_CHANGE_GAP = 0.55  # a different voice answers
MAX_GAP = 2.4
# Stereo places for characters, in order of first appearance (-1 left … 1 right).
STAGE_POSITIONS = (-0.32, 0.32, -0.18, 0.18, -0.45, 0.45, -0.08, 0.08)
NARRATOR_POSITION = 0.0

_MEAN_RE = re.compile(r"mean_volume:\s*(-?[\d.]+|-inf) dB")


@dataclass
class Clip:
    """One rendered piece of a line, on its way into the track."""

    source: Path  # provider audio (or None-equivalent silence placeholder)
    speaker: str
    voice: str
    segment: int  # index of the line it belongs to
    spoken: bool = True  # False: a silent stand-in (no key or a failed request)
    estimate: float = 1.0  # seconds, for silent stand-ins
    conditioned: Path | None = None
    mean_db: float | None = None


def stage_positions(speakers: list[str], *, narrator_names: set[str], centred: bool) -> dict[str, float]:
    """A fixed stereo place per speaker; the narrator (and a solo reader) stay centred."""
    places: dict[str, float] = {}
    next_place = 0
    for speaker in speakers:
        if speaker in places:
            continue
        if centred or speaker in narrator_names:
            places[speaker] = NARRATOR_POSITION
            continue
        places[speaker] = STAGE_POSITIONS[next_place % len(STAGE_POSITIONS)]
        next_place += 1
    return places


def gap_after(
    pause_ms: int, *, scale: float, same_speaker: bool, last: bool = False
) -> float:
    """Silence after a line: the script's pause, never shorter than the turn needs."""
    if last:
        return 0.0
    wanted = max(pause_ms, 0) / 1000.0 * scale
    floor = SAME_SPEAKER_GAP if same_speaker else SPEAKER_CHANGE_GAP
    return round(min(max(wanted, floor * max(scale, 0.8)), MAX_GAP), 3)


def pan_filter(position: float) -> str:
    """Constant-power pan of a mono clip into stereo."""
    angle = (max(-1.0, min(1.0, position)) + 1.0) * math.pi / 4.0
    left, right = math.cos(angle), math.sin(angle)
    # Scale so a centred voice keeps its level (cos 45° = 0.707 → 1.0).
    norm = math.sqrt(2.0)
    return f"pan=stereo|c0={left * norm:.4f}*c0|c1={right * norm:.4f}*c0"


async def _run_capture(args: list[str], timeout: float = 120.0) -> str:
    """Run ffmpeg and return its stderr (where analysis filters report)."""
    if shutil.which("ffmpeg") is None:
        raise FFmpegError("ffmpeg is not installed or not on PATH")
    process = await asyncio.create_subprocess_exec(
        "ffmpeg", "-hide_banner", "-nostats", "-y", *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
    except TimeoutError as exc:
        process.kill()
        await process.wait()
        raise FFmpegError(f"ffmpeg timed out after {timeout}s") from exc
    text = stderr.decode("utf-8", "replace")
    if process.returncode != 0:
        raise FFmpegError(text[-2000:] or f"ffmpeg exited with {process.returncode}")
    return text


# Trim leading/trailing silence (keeping a breath), then fade both edges.
# The tail keeps more room than the head: soft word endings ("…souffle") fade
# below the threshold and must never be cut.
_TRIM_AND_FADE = (
    "silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.04,"
    "areverse,"
    "silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.15,"
    "afade=t=in:d=0.06,"
    "areverse,"
    "afade=t=in:d=0.012"
)


async def condition(clip: Clip, out_path: Path) -> None:
    """Decode, trim and fade one clip to mono PCM, measuring its level on the way."""
    if not clip.spoken:
        await run_ffmpeg(
            [
                "-f", "lavfi", "-i", f"anullsrc=r={SAMPLE_RATE}:cl=mono",
                "-t", f"{max(clip.estimate, 0.05):.3f}",
                "-c:a", "pcm_s16le", str(out_path),
            ]
        )
        clip.conditioned, clip.mean_db = out_path, None
        return
    chain = (
        f"aresample={SAMPLE_RATE},aformat=sample_fmts=s16:channel_layouts=mono,"
        f"{_TRIM_AND_FADE},volumedetect"
    )
    stderr = await _run_capture(
        ["-i", str(clip.source), "-af", chain, "-c:a", "pcm_s16le", str(out_path)]
    )
    match = _MEAN_RE.search(stderr)
    clip.conditioned = out_path
    clip.mean_db = (
        float(match.group(1)) if match and match.group(1) != "-inf" else None
    )


def voice_gains(clips: list[Clip]) -> dict[str, float]:
    """One gain per voice (dB) bringing its average speech level to the target."""
    levels: dict[str, list[float]] = {}
    for clip in clips:
        if clip.spoken and clip.mean_db is not None and clip.mean_db > -70:
            levels.setdefault(clip.voice, []).append(clip.mean_db)
    gains: dict[str, float] = {}
    for voice, values in levels.items():
        # Average in the power domain: one quiet aside does not skew the voice.
        power = sum(10 ** (value / 10) for value in values) / len(values)
        mean = 10 * math.log10(power)
        gains[voice] = round(max(-MAX_CUT_DB, min(MAX_BOOST_DB, TARGET_MEAN_DB - mean)), 2)
    return gains


async def place(clip: Clip, out_path: Path, *, gain_db: float, position: float) -> float:
    """Apply the voice's gain and stage position; returns the clip's exact length."""
    assert clip.conditioned is not None
    await run_ffmpeg(
        [
            "-i", str(clip.conditioned),
            "-af", f"volume={gain_db:g}dB,{pan_filter(position)}",
            "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(out_path),
        ]
    )
    return await probe_duration(out_path)


async def silence(path: Path, seconds: float) -> Path:
    if not path.exists():
        await run_ffmpeg(
            [
                "-f", "lavfi", "-i", f"anullsrc=r={SAMPLE_RATE}:cl=stereo",
                "-t", f"{max(seconds, 0.02):.3f}",
                "-c:a", "pcm_s16le", str(path),
            ]
        )
    return path


async def join(
    parts: list[Path], out_path: Path, *, workdir: Path, loudness_lufs: float = -16.0
) -> None:
    """Join same-format PCM parts sample-exactly, normalise once, encode once."""
    listing = workdir / "_concat.txt"
    lines = []
    for path in parts:
        escaped = str(path).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    listing.write_text("\n".join(lines) + "\n", encoding="utf-8")
    await run_ffmpeg(
        [
            "-f", "concat", "-safe", "0", "-i", str(listing),
            "-af",
            f"loudnorm=I={loudness_lufs:g}:TP=-1.5:LRA=11,"
            f"aresample={SAMPLE_RATE},alimiter=limit=0.95",
            "-c:a", "libmp3lame", "-b:a", "160k",
            "-ar", str(SAMPLE_RATE), "-ac", "2",
            str(out_path),
        ],
        timeout=900,
    )


async def gather_limited(coros: list, limit: int = 6) -> list:
    """Run ffmpeg jobs a few at a time (one process per clip)."""
    semaphore = asyncio.Semaphore(limit)

    async def guarded(coro):
        async with semaphore:
            return await coro

    return await asyncio.gather(*(guarded(coro) for coro in coros))
