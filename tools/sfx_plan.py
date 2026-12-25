"""Turn the writer's ``(SFX: ...)`` cues into a timed sound plan.

The script writer already places one precise cue per scene.  This module
extracts those cues without asking the LLM again, anchors them to the rendered
narration segments, and adds a low-level ambience bed per scene from the
series' sound signature.  It is deliberately deterministic and pure so the
whole plan can be unit-tested without ffmpeg or a model.
"""

from __future__ import annotations

import difflib
import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

from core.script_format import UPPER, one_line_speeches
from memory.models import SFXCue, SFXPlan

SCENE_RE = re.compile(r"^\s*\[\s*SCENE\b([^\]]*)\]\s*$", re.IGNORECASE)
CUE_RE = re.compile(r"^\s*[\(\[]\s*SFX\s*:\s*(.+?)\s*[\)\]]\s*$", re.IGNORECASE)
BARE_CUE_RE = re.compile(r"^\s*SFX\s*:\s*(.+?)\s*$", re.IGNORECASE)
SPEAKER_RE = re.compile(rf"^([{UPPER}][{UPPER}0-9 .'\-]{{1,34}}):\s*(.+)$")
HEADING_RE = re.compile(r"^\s*#")
PAREN_RE = re.compile(r"^\s*\(.*\)\s*$")
WORD_RE = re.compile(r"[a-z0-9']+")


@dataclass
class ParsedLine:
    text: str
    speaker: str
    word_start: int
    word_end: int
    scene: int | None


@dataclass
class ParsedCue:
    text: str
    scene: int | None
    location: str
    word_offset: int
    next_line_index: int | None


@dataclass
class ParsedScript:
    cues: list[ParsedCue] = field(default_factory=list)
    lines: list[ParsedLine] = field(default_factory=list)
    scenes: list[dict[str, Any]] = field(default_factory=list)
    total_words: int = 0


@dataclass
class TimedSegment:
    id: int | None
    text: str
    start: float
    end: float
    word_start: int
    word_end: int


@dataclass
class AlignedCue:
    cue: ParsedCue
    start_s: float
    anchor_segment_id: int | None


def clean_text(text: str) -> str:
    cleaned = re.sub(r"[*_`#>]+", "", text)
    cleaned = re.sub(r"\[[^\]]{0,120}\]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _normalize(text: str) -> str:
    return " ".join(WORD_RE.findall(text.lower()))


def _words(text: str) -> list[str]:
    return _normalize(text).split()


def parse_script(script: str) -> ParsedScript:
    """Parse scene headers, spoken lines and SFX cues from a writer script."""
    parsed = ParsedScript()
    scene_index: int | None = None
    location = ""
    total_words = 0

    for raw_line in one_line_speeches(script).splitlines():
        line = raw_line.strip()
        if not line:
            continue

        scene_match = SCENE_RE.match(line)
        if scene_match:
            scene_index = len(parsed.scenes) + 1
            location = scene_match.group(1).strip()
            if location[:1].isdigit():
                parts = re.split(r"\s*[—–-]\s*", location, maxsplit=1)
                if len(parts) == 2:
                    location = parts[1]
            location = location.strip(" —-–")
            parsed.scenes.append(
                {
                    "index": scene_index,
                    "location": location,
                    "first_word": total_words,
                    "last_word": total_words,
                }
            )
            continue

        cue_match = CUE_RE.match(line) or BARE_CUE_RE.match(line)
        if cue_match:
            text = clean_text(cue_match.group(1))
            if text:
                parsed.cues.append(
                    ParsedCue(
                        text=text,
                        scene=scene_index,
                        location=location,
                        word_offset=total_words,
                        next_line_index=len(parsed.lines),
                    )
                )
            continue

        if HEADING_RE.match(line) or PAREN_RE.match(line):
            continue

        speaker_match = SPEAKER_RE.match(line)
        if speaker_match:
            speaker, text = speaker_match.group(1).strip(), speaker_match.group(2)
        else:
            speaker, text = "NARRATOR", line

        text = clean_text(text)
        if not text:
            continue
        words = len(text.split())
        parsed.lines.append(
            ParsedLine(
                text=text,
                speaker=speaker.upper(),
                word_start=total_words,
                word_end=total_words + words,
                scene=scene_index,
            )
        )
        total_words += words
        if scene_index is not None and parsed.scenes:
            parsed.scenes[-1]["last_word"] = total_words

    parsed.total_words = total_words
    # A cue at the very end of the script has no following line.
    for cue in parsed.cues:
        if cue.next_line_index is not None and cue.next_line_index >= len(parsed.lines):
            cue.next_line_index = None
    return parsed


def _timed_segments(segments: list[dict[str, Any]]) -> tuple[list[TimedSegment], float]:
    timed: list[TimedSegment] = []
    cursor = 0
    duration = 0.0
    for item in segments:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "")
        words = len(text.split())
        start = float(item.get("start") or cursor)
        end = float(item.get("end") or (start + float(item.get("duration") or 0.0)))
        if end < start:
            end = start
        timed.append(
            TimedSegment(
                id=item.get("id"),
                text=text,
                start=start,
                end=end,
                word_start=cursor,
                word_end=cursor + words,
            )
        )
        cursor += words
        duration = max(duration, end)
    return timed, duration


def _find_text_match(
    cue: ParsedCue,
    parsed: ParsedScript,
    timed: list[TimedSegment],
    start_at: int,
) -> tuple[int, TimedSegment] | None:
    if cue.next_line_index is None or cue.next_line_index >= len(parsed.lines):
        return None
    target = _normalize(parsed.lines[cue.next_line_index].text)
    if not target:
        return None
    target_head = " ".join(target.split()[:8])
    for index in range(start_at, len(timed)):
        candidate = _normalize(timed[index].text)
        if not candidate:
            continue
        if target_head and target_head in candidate:
            return index, timed[index]
        if difflib.SequenceMatcher(None, target, candidate).ratio() >= 0.5:
            return index, timed[index]
    return None


def _find_word_match(
    word_offset: int,
    timed: list[TimedSegment],
    start_at: int,
) -> tuple[int, TimedSegment] | None:
    for index in range(start_at, len(timed)):
        if timed[index].word_start >= word_offset:
            return index, timed[index]
    if timed:
        return len(timed) - 1, timed[-1]
    return None


def _time_for_word(
    word_offset: int,
    timed: list[TimedSegment],
    episode_duration: float,
    *,
    at_end: bool = False,
) -> float:
    if not timed:
        return 0.0 if not at_end else episode_duration
    if word_offset <= 0:
        return 0.0 if not at_end else timed[0].end
    for segment in timed:
        if at_end:
            if segment.word_start < word_offset <= segment.word_end:
                return segment.end
        elif segment.word_start <= word_offset < segment.word_end:
            return segment.start
    # The offset is exactly the end of the last segment, or beyond it.
    return episode_duration if at_end else timed[-1].start


def align_cues(
    parsed: ParsedScript,
    segments: list[dict[str, Any]],
) -> tuple[list[AlignedCue], float, bool]:
    """Anchor each cue to a narration segment.

    Returns ``(aligned, episode_duration, used_proportional_fallback)``.
    """
    timed, episode_duration = _timed_segments(segments)
    if not parsed.cues:
        return [], episode_duration, False
    if not timed or parsed.total_words <= 0:
        aligned = [
            AlignedCue(cue=cue, start_s=0.0, anchor_segment_id=None)
            for cue in parsed.cues
        ]
        return aligned, episode_duration, True

    timed_words = timed[-1].word_end if timed else 0
    drift = timed_words / parsed.total_words if parsed.total_words else 1.0
    proportional = drift < 0.8 or drift > 1.2 or timed_words <= 0

    if proportional:
        aligned = [
            AlignedCue(
                cue=cue,
                start_s=max(
                    0.0,
                    episode_duration * cue.word_offset / max(1, parsed.total_words),
                ),
                anchor_segment_id=None,
            )
            for cue in parsed.cues
        ]
        return aligned, episode_duration, True

    aligned: list[AlignedCue] = []
    cursor = 0
    for cue in parsed.cues:
        match = _find_text_match(cue, parsed, timed, cursor)
        if match is None:
            match = _find_word_match(cue.word_offset, timed, cursor)
        if match is None:
            aligned.append(
                AlignedCue(
                    cue=cue,
                    start_s=max(
                        0.0,
                        episode_duration * cue.word_offset / max(1, parsed.total_words),
                    ),
                    anchor_segment_id=None,
                )
            )
            continue
        index, segment = match
        cursor = index
        if cue.next_line_index is None and cue.word_offset >= parsed.total_words:
            start = segment.end
        else:
            start = max(0.0, segment.start - 0.35)
        aligned.append(
            AlignedCue(
                cue=cue,
                start_s=min(start, max(0.0, episode_duration - 0.25)),
                anchor_segment_id=segment.id,
            )
        )
    return aligned, episode_duration, False


def stable_seed(*parts: Any) -> int:
    material = "|".join(str(part) for part in parts if part not in (None, ""))
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return int(digest[:8], 16) % 2_147_483_647


def _with_feedback(prompt: str, feedback: str, max_chars: int) -> str:
    note = feedback.strip().rstrip(".")
    if note:
        prompt = f"{prompt} Director note: {note}."
    return prompt[:max_chars]


def _one_shot_prompt(cue: str, max_chars: int, feedback: str = "") -> str:
    cue = cue.strip().rstrip(".")
    prompt = (
        f"TrackType: SFX. {cue}. Realistic foley, close perspective, "
        "no music, no dialogue."
    )
    return _with_feedback(prompt, feedback, max_chars)


def _ambience_prompt(
    signature: str,
    location: str,
    genre: str,
    tone: str,
    max_chars: int,
    feedback: str = "",
) -> str:
    base = (signature.strip() or f"{genre or 'cinematic'} room tone").rstrip(".")
    where = f" Location: {location.strip().rstrip('.')}." if location else ""
    prompt = (
        f"TrackType: SFX. Continuous low-level ambience bed: {base}.{where} "
        f"Genre: {genre or 'audio drama'}. Tone: {tone or 'atmospheric'}. "
        "No music, no dialogue, no sudden transients, seamless loop, subtle."
    )
    return _with_feedback(prompt, feedback, max_chars)


def build_plan(
    script: str,
    timed_segments: list[dict[str, Any]],
    *,
    series_voice_signature: str = "",
    genre: str = "",
    tone: str = "",
    model: str = "small-sfx",
    max_one_shots: int = 12,
    max_ambience_beds: int = 3,
    ambience_seconds: int = 24,
    one_shot_max_seconds: float = 12.0,
    gain_one_shot_db: float = -7.0,
    gain_ambience_db: float = -26.0,
    prompt_max_chars: int = 400,
    feedback: str = "",
    take: int = 0,
) -> SFXPlan:
    parsed = parse_script(script)
    aligned, episode_duration, proportional = align_cues(parsed, timed_segments)
    notes: list[str] = []
    if episode_duration <= 0:
        return SFXPlan(
            model=model,
            episode_duration_s=0.0,
            notes=["No narration timings were available; SFX was skipped."],
        )
    if proportional and parsed.cues:
        notes.append(
            "SFX cues were placed proportionally; the TTS script and source "
            "script word counts drifted."
        )

    one_shots: list[SFXCue] = []
    for item in aligned:
        cue = item.cue
        words = max(1, len(cue.text.split()))
        duration = min(
            max(1.5, one_shot_max_seconds),
            max(2.0, 2.0 + words * 0.25),
        )
        start = max(0.0, item.start_s)
        end = min(episode_duration, start + duration) if episode_duration else start + duration
        if end - start < 0.8:
            notes.append(f"Skipped cue '{cue.text}' — no room in the narration.")
            continue
        prompt = _one_shot_prompt(cue.text, prompt_max_chars, feedback)
        one_shots.append(
            SFXCue(
                id=f"one-{len(one_shots) + 1:02d}",
                kind="one_shot",
                prompt=prompt,
                scene=cue.scene,
                source_line=cue.text,
                anchor_segment_id=item.anchor_segment_id,
                start_s=round(start, 3),
                end_s=round(end, 3),
                duration_s=round(end - start, 3),
                gain_db=gain_one_shot_db,
                fade_in_s=0.05,
                fade_out_s=0.3,
                loop=False,
                duck=False,
                seed=stable_seed(prompt, round(end - start, 3), take or None),
            )
        )
    if len(one_shots) > max_one_shots:
        notes.append(f"Kept the first {max_one_shots} one-shot cues.")
        one_shots = one_shots[:max_one_shots]

    beds: list[SFXCue] = []
    if (
        max_ambience_beds > 0
        and parsed.scenes
        and (series_voice_signature.strip() or genre.strip() or tone.strip())
    ):
        timed, _ = _timed_segments(timed_segments)
        for scene in parsed.scenes:
            if scene["last_word"] <= scene["first_word"]:
                continue
            start = _time_for_word(scene["first_word"], timed, episode_duration)
            end = _time_for_word(
                scene["last_word"],
                timed,
                episode_duration,
                at_end=True,
            )
            start = max(0.0, start - 0.3)
            end = min(episode_duration, end + 0.5) if episode_duration else end + 0.5
            if end - start < 2.0:
                continue
            prompt = _ambience_prompt(
                series_voice_signature,
                str(scene.get("location") or ""),
                genre,
                tone,
                prompt_max_chars,
                feedback,
            )
            beds.append(
                SFXCue(
                    id=f"amb-{len(beds) + 1:02d}",
                    kind="ambience",
                    prompt=prompt,
                    scene=scene.get("index"),
                    source_line=str(scene.get("location") or ""),
                    start_s=round(start, 3),
                    end_s=round(end, 3),
                    duration_s=float(max(4, ambience_seconds)),
                    gain_db=gain_ambience_db,
                    fade_in_s=2.0,
                    fade_out_s=3.0,
                    loop=True,
                    duck=True,
                    seed=stable_seed(prompt, ambience_seconds, take or None),
                )
            )
        if len(beds) > max_ambience_beds:
            notes.append(f"Kept {max_ambience_beds} ambience beds.")
            beds = beds[:max_ambience_beds]

    cues = sorted([*beds, *one_shots], key=lambda cue: (cue.start_s, cue.kind))
    if not cues:
        notes.append("No SFX cues or ambience beds were planned.")
    return SFXPlan(
        model=model,
        episode_duration_s=round(episode_duration, 3),
        cues=cues,
        notes=notes,
    )
