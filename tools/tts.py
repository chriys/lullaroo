"""Narration tool built on OpenAI TTS.

Each TTS segment becomes its own mp3 (long lines are split under the API's
character limit), all segments are concatenated into a single episode track,
and exact timings are measured with ffprobe.  When no OpenAI key is present we
generate timed silence instead, so the rest of the production line — especially
the animated video — still runs end to end.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from core.config import Settings
from core.logging import get_logger
from memory.models import TTS_VOICES, TTSSegment
from tools.ffmpeg import FFmpegError, probe_duration, run_ffmpeg, write_silence

logger = get_logger("lullaroo.tts")

OPENAI_SPEECH_URL = "https://api.openai.com/v1/audio/speech"
LEAD_IN = 0.7
TAIL = 1.1
SAMPLE_RATE = 24000


class TTSRequestError(RuntimeError):
    pass


@dataclass
class SynthesisResult:
    audio_path: Path
    duration: float
    segments: list[dict] = field(default_factory=list)
    narration: bool = False
    note: str = ""


def _normalize_voice(voice: str, fallback: str) -> str:
    cleaned = (voice or "").strip().lower()
    return cleaned if cleaned in TTS_VOICES else fallback


def sanitize_for_speech(text: str) -> str:
    cleaned = re.sub(r"[*_`#>]+", "", text)
    cleaned = re.sub(r"\[[^\]]{0,80}\]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def split_for_tts(text: str, limit: int) -> list[str]:
    text = sanitize_for_speech(text)
    if not text:
        return []
    if len(text) <= limit:
        return [text]
    sentences = re.split(r"(?<=[.!?…])\s+", text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > limit:
            words = sentence.split()
            piece = ""
            for word in words:
                if len(piece) + len(word) + 1 > limit:
                    if piece:
                        chunks.append(piece.strip())
                    piece = word
                else:
                    piece = f"{piece} {word}".strip()
            if piece:
                chunks.append(piece.strip())
            continue
        if len(current) + len(sentence) + 1 > limit:
            if current:
                chunks.append(current.strip())
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current.strip())
    return chunks


def estimate_seconds(text: str) -> float:
    words = len(text.split())
    return max(0.9, words / 2.55 + 0.25)


class TTSTool:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._silence_cache: dict[int, Path] = {}
        self._client: httpx.AsyncClient | None = None

    async def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=20.0))
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _openai_speech(self, text: str, voice: str, out_path: Path) -> None:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                client = await self._http()
                response = await client.post(
                    OPENAI_SPEECH_URL,
                    headers={"Authorization": f"Bearer {self.settings.openai_api_key}"},
                    json={
                        "model": self.settings.tts_model,
                        "voice": voice,
                        "input": text,
                        "response_format": "mp3",
                        "speed": self.settings.tts_speed,
                    },
                )
                if response.status_code != 200:
                    raise TTSRequestError(
                        f"OpenAI TTS {response.status_code}: {response.text[:300]}"
                    )
                out_path.write_bytes(response.content)
                return
            except (httpx.HTTPError, TTSRequestError) as exc:
                last_error = exc
                await asyncio.sleep(1.2 * (attempt + 1))
        raise TTSRequestError(str(last_error))

    async def _silence(self, directory: Path, seconds: float) -> Path:
        key = max(50, int(round(seconds * 1000)))
        if key not in self._silence_cache:
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / f"{key:05d}ms.mp3"
            if not path.exists():
                await write_silence(path, key / 1000, sample_rate=SAMPLE_RATE)
            self._silence_cache[key] = path
        return self._silence_cache[key]

    async def synthesize(
        self,
        *,
        title: str,
        segments: list[TTSSegment],
        episode_dir: Path,
    ) -> SynthesisResult:
        audio_dir = episode_dir / "audio"
        segment_dir = audio_dir / "segments"
        silence_dir = audio_dir / "_silence"
        segment_dir.mkdir(parents=True, exist_ok=True)
        silence_dir.mkdir(parents=True, exist_ok=True)

        concat_entries: list[tuple[str, int | None, bool, float]] = []
        # (path, segment_index, is_pause, estimated_duration)
        segment_meta: list[dict] = []
        failures = 0
        synthesized = 0

        lead_path = await self._silence(silence_dir, LEAD_IN)
        concat_entries.append((str(lead_path), None, False, LEAD_IN))

        spoken_segments = [seg for seg in segments if sanitize_for_speech(seg.text)]
        total = len(spoken_segments)
        for index, segment in enumerate(spoken_segments):
            voice = _normalize_voice(segment.voice, self.settings.tts_default_voice)
            chunks = split_for_tts(segment.text, self.settings.tts_max_chars)
            chunk_paths: list[Path] = []
            for chunk_index, chunk in enumerate(chunks):
                path = segment_dir / f"seg-{index:03d}-{chunk_index:02d}.mp3"
                estimated = estimate_seconds(chunk)
                if self.settings.tts_available:
                    try:
                        await self._openai_speech(chunk, voice, path)
                        synthesized += 1
                    except TTSRequestError as exc:
                        logger.warning("tts failed for segment %d: %s", index, exc)
                        failures += 1
                        await write_silence(path, estimated, sample_rate=SAMPLE_RATE)
                else:
                    await write_silence(path, estimated, sample_rate=SAMPLE_RATE)
                chunk_paths.append(path)
                concat_entries.append((str(path), index, False, estimated))
            pause_seconds = max(segment.pause_after_ms, 0) / 1000.0
            if pause_seconds > 0.02:
                pause_path = await self._silence(silence_dir, pause_seconds)
                concat_entries.append((str(pause_path), index, True, pause_seconds))
            segment_meta.append(
                {
                    "index": index,
                    "id": segment.id or index + 1,
                    "speaker": segment.speaker,
                    "voice": voice,
                    "text": segment.text,
                    "direction": segment.direction,
                    "pause_after_ms": segment.pause_after_ms,
                    "chunks": [str(path.relative_to(episode_dir)) for path in chunk_paths],
                }
            )
            if (index + 1) % 12 == 0:
                logger.info("tts progress %d/%d", index + 1, total)

        tail_path = await self._silence(silence_dir, TAIL)
        concat_entries.append((str(tail_path), None, False, TAIL))

        concat_file = audio_dir / "_concat.txt"
        lines = []
        for path, _, _, _ in concat_entries:
            escaped = path.replace("'", "'\\''")
            lines.append(f"file '{escaped}'")
        concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        audio_path = audio_dir / "episode.mp3"
        await run_ffmpeg(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_file),
                "-c:a",
                "libmp3lame",
                "-ar",
                str(SAMPLE_RATE),
                "-ac",
                "1",
                "-b:a",
                "128k",
                str(audio_path),
            ],
            timeout=600,
        )

        # Measure real durations and build an accurate timing map.
        durations: dict[str, float] = {}
        for path, _, _, estimated in concat_entries:
            try:
                durations[path] = await probe_duration(path)
            except FFmpegError:
                durations[path] = estimated
        cursor = 0.0
        starts: dict[int, float] = {}
        lengths: dict[int, float] = {}
        for path, seg_index, is_pause, _ in concat_entries:
            duration = durations[path]
            if seg_index is not None:
                starts.setdefault(seg_index, cursor)
                if not is_pause:
                    lengths[seg_index] = lengths.get(seg_index, 0.0) + duration
            cursor += duration

        timed_segments = []
        for meta in segment_meta:
            index = meta["index"]
            start = starts.get(index, 0.0)
            timed_segments.append(
                {
                    **{k: v for k, v in meta.items() if k != "index"},
                    "start": round(start, 3),
                    "end": round(start + lengths.get(index, 0.0), 3),
                    "duration": round(lengths.get(index, 0.0), 3),
                }
            )

        duration = await probe_duration(audio_path)
        note = ""
        narration = self.settings.tts_available and failures == 0 and synthesized > 0
        if not self.settings.tts_available:
            note = (
                "No OPENAI_API_KEY set — Lullaroo generated a timed silent track so the "
                "video pipeline can complete. Add a key and regenerate media for narration."
            )
        elif failures:
            note = f"{failures} narration chunk(s) fell back to silence after TTS errors."

        logger.info(
            "audio ready %.1fs, %d segments, narration=%s", duration, len(timed_segments), narration
        )
        return SynthesisResult(
            audio_path=audio_path,
            duration=duration,
            segments=timed_segments,
            narration=narration,
            note=note,
        )
