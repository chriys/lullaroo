"""Narration rendering on ElevenLabs and Google Cloud Chirp 3 HD.

Each TTS segment becomes its own clip (long lines are split under the provider's
character limit); ``tools.assembly`` trims, levels, places and joins the clips
into one smooth track, and exact timings come from the joined clips.  When the chosen provider has no
API key we generate timed silence instead, so the rest of the production line —
especially the animated video — still runs end to end.

Acting is provider-specific:

* ElevenLabs ``eleven_v3`` gets inline audio tags (``[whispers]``, ``[sad]``…)
  and expressive voice settings derived from the segment's direction.
* Chirp 3 HD has no SSML and rejects the ``pitch`` parameter, so the direction
  becomes speaking rate and volume gain.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

import httpx

from core.config import Settings
from core.logging import get_logger
from core.pronunciation import apply_pronunciations
from core.provider_errors import explain
from core.voices import (
    default_narrator_voice,
    elevenlabs_performance,
    elevenlabs_script,
    elevenlabs_speed,
    emotion_for,
    google_audio_config,
    is_valid_voice,
    localize_voice,
    narration_style,
    normalize_provider,
    provider_env,
    provider_label,
    provider_model,
    provider_spec,
    resolve_character_voice,
)
from memory.models import TTSSegment
from tools import assembly
from tools.ffmpeg import probe_duration

logger = get_logger("lullaroo.tts")

LEAD_IN = 0.7
TAIL = 1.1
NARRATOR_SPEAKERS = {
    "NARRATOR",
    "NARRATION",
    "NARRATIVE",
    "VOICE OVER",
    "V.O.",
    "ANNOUNCER",
}


def _voice_seed(voice: str) -> int:
    return int(hashlib.sha1(voice.encode()).hexdigest()[:8], 16)


def tts_provider_name(provider_id: str) -> str:
    return "Google Cloud TTS" if provider_id == "google_chirp3" else "ElevenLabs"


class TTSRequestError(RuntimeError):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class SynthesisResult:
    audio_path: Path
    duration: float
    segments: list[dict] = field(default_factory=list)
    narration: bool = False
    note: str = ""
    provider: str = ""
    model: str = ""
    narration_path: Path | None = None
    pronounced: int = 0


def sanitize_for_speech(text: str) -> str:
    cleaned = re.sub(r"[*_`#>]+", "", text)
    cleaned = re.sub(r"\[[^\]]{0,80}\]", " ", cleaned)
    cleaned = re.sub(r"\(\s*SFX\s*:[^)]{0,200}\)", " ", cleaned, flags=re.IGNORECASE)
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


def _segment_voice(
    provider: str, segment: TTSSegment, narrator: str, single_narrator: bool = False
) -> str:
    if single_narrator:
        # The normalizer stamps every segment with the director's narrator pick.
        return segment.voice if is_valid_voice(provider, segment.voice) else narrator
    speaker = (segment.speaker or "NARRATOR").strip().upper()
    if speaker in NARRATOR_SPEAKERS:
        # Honour the director's narrator pick; fall back only for old scripts.
        return segment.voice if is_valid_voice(provider, segment.voice) else narrator
    return resolve_character_voice(provider, segment.voice)


class TTSTool:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: httpx.AsyncClient | None = None

    async def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=20.0))
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _post(self, url: str, *, headers: dict[str, str], payload: dict, params: dict | None = None) -> bytes:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                client = await self._http()
                response = await client.post(url, headers=headers, json=payload, params=params)
                if response.status_code == 200:
                    return response.content
                message = f"TTS {response.status_code}: {response.text[:300]}"
                if response.status_code in {401, 403}:
                    raise TTSRequestError(message, response.status_code)
                if response.status_code in {408, 409, 425, 429, 500, 502, 503, 504}:
                    last_error = TTSRequestError(message, response.status_code)
                    await asyncio.sleep(1.2 * (attempt + 1))
                    continue
                raise TTSRequestError(message, response.status_code)
            except httpx.HTTPError as exc:
                last_error = exc
                await asyncio.sleep(1.2 * (attempt + 1))
        raise TTSRequestError(str(last_error), getattr(last_error, "status", 0))

    async def _elevenlabs_speech(
        self,
        text: str,
        voice: str,
        out_path: Path,
        direction: str,
        style: str | None = None,
        *,
        previous_text: str = "",
        next_text: str = "",
    ) -> None:
        key = self.settings.elevenlabs_api_key
        if not key:
            raise TTSRequestError("ELEVENLABS_API_KEY is not set", 401)
        spec = provider_spec("elevenlabs")
        model = self.settings.elevenlabs_model or "eleven_v3"
        emotion = emotion_for(direction, text)
        payload: dict = {
            "text": elevenlabs_script(text, emotion, model),
            "model_id": model,
            "voice_settings": {
                **elevenlabs_performance(emotion, style),
                "speed": elevenlabs_speed(self.settings.tts_speed, style),
            },
            # Same seed per voice: a character sounds like itself from line to line.
            "seed": _voice_seed(voice),
        }
        if model.startswith("eleven_v3"):
            # v3 offers Creative (0), Natural (0.5) and Robust (1): Natural keeps one
            # steady, human delivery across hundreds of separate requests.
            payload["voice_settings"]["stability"] = 0.5
        if not model.startswith("eleven_v3"):
            # Older models shape intonation from the surrounding lines (v3 does not
            # accept these fields).
            if previous_text:
                payload["previous_text"] = previous_text
            if next_text:
                payload["next_text"] = next_text
        url = f"{self.settings.elevenlabs_base_url.rstrip('/')}/text-to-speech/{quote(voice, safe='')}"
        headers = {
            "xi-api-key": key,
            "Accept": "audio/mpeg",
            "Content-Type": "application/json",
        }
        params = {"output_format": self.settings.elevenlabs_output_format}
        try:
            audio = await self._post(url, headers=headers, payload=payload, params=params)
        except TTSRequestError as exc:
            fallback = spec.fallback_model
            model_blocked = exc.status in {400, 403, 404, 422}
            if not fallback or model == fallback or not model_blocked:
                raise
            logger.warning("ElevenLabs model %s rejected; retrying with %s", model, fallback)
            payload["model_id"] = fallback
            payload["text"] = text
            if previous_text:
                payload["previous_text"] = previous_text
            if next_text:
                payload["next_text"] = next_text
            try:
                audio = await self._post(url, headers=headers, payload=payload, params=params)
            except TTSRequestError as retry_exc:
                raise TTSRequestError(str(retry_exc), retry_exc.status) from retry_exc
        out_path.write_bytes(audio)

    async def _google_speech(
        self,
        text: str,
        voice: str,
        out_path: Path,
        direction: str,
        style: str | None = None,
    ) -> None:
        key = self.settings.google_tts_api_key
        if not key:
            raise TTSRequestError("GOOGLE_TTS_API_KEY is not set", 401)
        emotion = emotion_for(direction, text)
        locale = (
            "-".join(voice.split("-")[:2])
            if re.match(r"^[a-z]{2,3}-[A-Z]{2}-", voice)
            else self.settings.google_tts_language_code
        )
        payload = {
            "input": {"text": text},
            "voice": {"languageCode": locale, "name": voice},
            "audioConfig": google_audio_config(emotion, self.settings.tts_speed, style),
        }
        headers = {"X-Goog-Api-Key": key, "Content-Type": "application/json"}
        url = f"{self.settings.google_tts_base_url.rstrip('/')}/text:synthesize"
        # The key travels in the header only, never in the URL.
        response = await self._post(url, headers=headers, payload=payload)
        try:
            audio_content = json.loads(response.decode("utf-8")).get("audioContent")
        except (ValueError, AttributeError) as exc:
            raise TTSRequestError(f"Chirp 3 HD returned malformed JSON: {exc}") from exc
        if not audio_content:
            raise TTSRequestError("Chirp 3 HD returned no audioContent")
        try:
            out_path.write_bytes(base64.b64decode(audio_content))
        except (ValueError, TypeError) as exc:
            raise TTSRequestError(f"Chirp 3 HD returned invalid audio: {exc}") from exc

    async def _speak(
        self,
        provider: str,
        text: str,
        voice: str,
        out_path: Path,
        direction: str,
        style: str | None = None,
        *,
        previous_text: str = "",
        next_text: str = "",
    ) -> None:
        if provider == "google_chirp3":
            await self._google_speech(text, voice, out_path, direction, style)
        else:
            await self._elevenlabs_speech(
                text,
                voice,
                out_path,
                direction,
                style,
                previous_text=previous_text,
                next_text=next_text,
            )

    async def preview(
        self,
        *,
        text: str,
        out_path: Path,
        provider: str | None = None,
        voice: str | None = None,
        narration_style_id: str | None = None,
        pronunciations: dict[str, str] | None = None,
        language: str | None = None,
    ) -> str:
        """Speak a short sample so the director can hear a pronunciation.

        Returns the exact text sent to the provider.
        """
        provider_id = normalize_provider(
            provider or self.settings.resolved_tts_provider,
            self.settings.resolved_tts_provider,
        )
        if not self.settings.tts_provider_available(provider_id):
            raise TTSRequestError(f"{provider_label(provider_id)} has no API key", 401)
        spoken, _ = apply_pronunciations(text, pronunciations or {})
        out_path.parent.mkdir(parents=True, exist_ok=True)
        await self._speak(
            provider_id,
            spoken,
            localize_voice(provider_id, voice or default_narrator_voice(provider_id), language),
            out_path,
            "",
            narration_style_id,
        )
        return spoken

    async def synthesize(
        self,
        *,
        title: str,
        segments: list[TTSSegment],
        episode_dir: Path,
        provider: str | None = None,
        single_narrator: bool = False,
        narration_style_id: str | None = None,
        pronunciations: dict[str, str] | None = None,
        language: str | None = None,
    ) -> SynthesisResult:
        provider_id = normalize_provider(
            provider or self.settings.resolved_tts_provider,
            self.settings.resolved_tts_provider,
        )
        available = self.settings.tts_provider_available(provider_id)
        narrator = default_narrator_voice(provider_id)
        model = provider_model(provider_id, self.settings)
        style = narration_style(narration_style_id)

        audio_dir = episode_dir / "audio"
        segment_dir = audio_dir / "segments"
        work_dir = audio_dir / "_work"
        if work_dir.exists():
            shutil.rmtree(work_dir)
        segment_dir.mkdir(parents=True, exist_ok=True)
        work_dir.mkdir(parents=True, exist_ok=True)

        failures = 0
        synthesized = 0
        pronounced = 0

        # ---------------------------------------------------- 1. render lines
        spoken_segments = [seg for seg in segments if sanitize_for_speech(seg.text)]
        total = len(spoken_segments)
        clips: list[assembly.Clip] = []
        segment_meta: list[dict] = []
        for index, segment in enumerate(spoken_segments):
            voice = localize_voice(
                provider_id,
                _segment_voice(provider_id, segment, narrator, single_narrator),
                language,
            )
            speaker = (segment.speaker or "NARRATOR").strip().upper()
            chunks = split_for_tts(segment.text, self.settings.tts_max_chars)
            chunk_paths: list[Path] = []
            for chunk_index, chunk in enumerate(chunks):
                path = segment_dir / f"seg-{index:03d}-{chunk_index:02d}.mp3"
                clip = assembly.Clip(
                    source=path,
                    speaker=speaker,
                    voice=voice,
                    segment=index,
                    spoken=False,
                    estimate=estimate_seconds(chunk),
                )
                if available:
                    spoken, swaps = apply_pronunciations(chunk, pronunciations or {})
                    pronounced += swaps
                    try:
                        await self._speak(
                            provider_id,
                            spoken,
                            voice,
                            path,
                            segment.direction,
                            narration_style_id,
                            previous_text=_neighbour_text(spoken_segments, index, -1),
                            next_text=_neighbour_text(spoken_segments, index, 1),
                        )
                        synthesized += 1
                        clip.spoken = True
                    except TTSRequestError as exc:
                        problem = explain(
                            exc.status,
                            str(exc),
                            provider=tts_provider_name(provider_id),
                            role="narration",
                        )
                        if problem is not None and problem.kind in {"credit", "key"}:
                            # Every later chunk would fail the same way: stop with a
                            # clear reason instead of rendering a silent episode.
                            raise problem from exc
                        logger.warning("tts failed for segment %d: %s", index, exc)
                        failures += 1
                chunk_paths.append(path)
                clips.append(clip)
            segment_meta.append(
                {
                    "index": index,
                    "id": segment.id or index + 1,
                    "speaker": speaker,
                    "voice": voice,
                    "text": segment.text,
                    "direction": segment.direction,
                    "pause_after_ms": segment.pause_after_ms,
                    "kind": segment.kind,
                    "chunks": [
                        str(path.relative_to(episode_dir))
                        for path, clip in zip(chunk_paths, clips[-len(chunk_paths):], strict=True)
                        if clip.spoken
                    ],
                }
            )
            if (index + 1) % 12 == 0:
                logger.info("tts progress %d/%d", index + 1, total)

        # ------------------------------------- 2. condition, level and place
        await assembly.gather_limited(
            [
                assembly.condition(clip, work_dir / f"c-{number:04d}.wav")
                for number, clip in enumerate(clips)
            ]
        )
        gains = assembly.voice_gains(clips)
        positions = assembly.stage_positions(
            [clip.speaker for clip in clips],
            narrator_names=NARRATOR_SPEAKERS,
            # One narrator reads every role: a fixed place per character still
            # tells the listener who is talking.
            centred=False,
        )
        placed_paths = [work_dir / f"p-{number:04d}.wav" for number in range(len(clips))]
        lengths = await assembly.gather_limited(
            [
                assembly.place(
                    clip,
                    placed_paths[number],
                    gain_db=gains.get(clip.voice, 0.0),
                    position=positions.get(clip.speaker, 0.0),
                )
                for number, clip in enumerate(clips)
            ]
        )

        # ------------------------------------------------ 3. space and time
        parts: list[Path] = [await assembly.silence(work_dir / "lead.wav", LEAD_IN)]
        cursor = LEAD_IN
        starts: dict[int, float] = {}
        ends: dict[int, float] = {}
        for number, clip in enumerate(clips):
            nxt = clips[number + 1] if number + 1 < len(clips) else None
            starts.setdefault(clip.segment, cursor)
            parts.append(placed_paths[number])
            cursor += lengths[number]
            ends[clip.segment] = cursor
            if nxt is None:
                continue
            meta = segment_meta[clip.segment]
            if nxt.segment == clip.segment:
                gap = assembly.CHUNK_GAP
            elif meta["kind"] == "announce":
                gap = assembly.ANNOUNCE_GAP
            else:
                gap = assembly.gap_after(
                    int(meta["pause_after_ms"] or 0),
                    scale=style.pause_scale,
                    # An announcement opens a new turn, even after the narrator.
                    same_speaker=nxt.speaker == clip.speaker
                    and segment_meta[nxt.segment]["kind"] != "announce",
                )
            gap_path = work_dir / f"gap-{int(round(gap * 1000)):05d}.wav"
            parts.append(await assembly.silence(gap_path, gap))
            cursor += gap
        parts.append(await assembly.silence(work_dir / "tail.wav", TAIL))

        narration_path = audio_dir / "narration.mp3"
        await assembly.join(parts, narration_path, workdir=work_dir)
        # Keep ``episode.mp3`` as the narration master until sound design
        # replaces it with the mixed track.
        audio_path = audio_dir / "episode.mp3"
        shutil.copy2(narration_path, audio_path)
        shutil.rmtree(work_dir, ignore_errors=True)

        timed_segments = []
        for meta in segment_meta:
            index = meta["index"]
            start = starts.get(index, 0.0)
            end = ends.get(index, start)
            timed_segments.append(
                {
                    **{k: v for k, v in meta.items() if k != "index"},
                    "pan": positions.get(meta["speaker"], 0.0),
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "duration": round(end - start, 3),
                }
            )

        duration = await probe_duration(audio_path)
        note = ""
        narration = available and failures == 0 and synthesized > 0
        if not available:
            note = (
                f"No {provider_env(provider_id)} set for {provider_label(provider_id)} — "
                "Lullaroo generated a timed silent track so the video pipeline can complete. "
                "Add the key or choose the other narrator, then regenerate media."
            )
        elif failures:
            note = f"{failures} narration chunk(s) fell back to silence after TTS errors."

        logger.info(
            "audio ready %.1fs, %d segments, %d voices, provider=%s narration=%s",
            duration,
            len(timed_segments),
            len(gains),
            provider_id,
            narration,
        )
        return SynthesisResult(
            audio_path=audio_path,
            narration_path=narration_path,
            duration=duration,
            segments=timed_segments,
            narration=narration,
            note=note,
            provider=provider_id,
            model=model,
            pronounced=pronounced,
        )


def _neighbour_text(segments: list[TTSSegment], index: int, step: int) -> str:
    """The neighbouring line, as context for a natural delivery (never spoken)."""
    other = index + step
    if 0 <= other < len(segments):
        return sanitize_for_speech(segments[other].text)[:400]
    return ""
