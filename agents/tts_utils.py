"""Deterministic cleanup and casting shared by the voice adapter and demo engine."""

from __future__ import annotations

import re
from dataclasses import dataclass

from core.script_format import UPPER, one_line_speeches
from core.voices import (
    default_narrator_voice,
    provider_spec,
    resolve_cast,
    resolve_character_voice,
)
from memory.models import CharacterBible, TTSScript, TTSSegment

NARRATOR_NAMES = {
    "NARRATOR",
    "NARRATION",
    "NARRATIVE",
    "VOICE OVER",
    "V.O.",
    "ANNOUNCER",
    "NARRATEUR",
    "NARRATRICE",
    "VOIX OFF",
}
SPEAKER_RE = re.compile(rf"^([{UPPER}][{UPPER}0-9 .'\-]{{1,34}}):\s*(.+)$")
_PARENTHETICAL = re.compile(r"\(([^()]{0,200})\)")


def clean_spoken_text(text: str) -> str:
    cleaned = re.sub(r"[*_`#>]+", "", text)
    cleaned = re.sub(r"\[[^\]]{0,120}\]", " ", cleaned)
    cleaned = re.sub(r"\(\s*SFX\s*:[^)]{0,200}\)", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def split_sentences(text: str, limit: int) -> list[str]:
    if len(text) <= limit:
        return [text]
    sentences = re.split(r"(?<=[.!?…])\s+", text)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if len(sentence) > limit:
            if current:
                chunks.append(current.strip())
                current = ""
            words = sentence.split()
            piece = ""
            for word in words:
                if len(piece) + len(word) + 1 > limit:
                    chunks.append(piece.strip())
                    piece = word
                else:
                    piece = f"{piece} {word}".strip()
            if piece:
                chunks.append(piece.strip())
            continue
        if len(current) + len(sentence) + 1 > limit:
            chunks.append(current.strip())
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        chunks.append(current.strip())
    return [chunk for chunk in chunks if chunk]


def _voice_lookup(
    provider: str,
    characters: CharacterBible,
    voice_map: dict[str, str] | None,
    *,
    single_narrator: bool = False,
) -> tuple[dict[str, str], str]:
    mapping = resolve_cast(
        provider,
        list(characters.characters),
        voice_map or {},
        single_narrator=single_narrator,
    )
    narrator = mapping.get("NARRATOR") or default_narrator_voice(provider)
    lookup: dict[str, str] = {}
    first_name_counts: dict[str, int] = {}
    for character in characters.characters:
        first = character.name.split()[0].upper() if character.name.split() else ""
        if first:
            first_name_counts[first] = first_name_counts.get(first, 0) + 1
    for character in characters.characters:
        voice = mapping.get(character.name.upper()) or mapping.get(character.id)
        if not voice:
            voice = resolve_character_voice(provider, character.voice)
        lookup[character.name.upper()] = voice
        lookup[character.name.lower()] = voice
        lookup[character.id] = voice
        parts = character.name.split()
        if parts and first_name_counts.get(parts[0].upper()) == 1:
            # Scripts often use a first name even when the bible uses a full name.
            lookup[parts[0].upper()] = voice
            lookup[parts[0].lower()] = voice
    return lookup, narrator


def normalize_tts_script(
    script: TTSScript,
    characters: CharacterBible,
    *,
    provider: str,
    voice_map: dict[str, str] | None = None,
    single_narrator: bool = False,
) -> TTSScript:
    """Guarantee legal provider voices, clean text, sequential ids and sane pauses."""
    lookup, narrator = _voice_lookup(
        provider, characters, voice_map, single_narrator=single_narrator
    )
    provider_ids = {voice.id for voice in provider_spec(provider).voices}
    used = set(lookup.values()) | {narrator}
    normalized: list[TTSSegment] = []

    def speaker_voice(speaker: str, raw_voice: str) -> str:
        voice = (
            lookup.get(speaker)
            or lookup.get(speaker.upper())
            or lookup.get(speaker.split()[0].upper() if speaker.split() else speaker)
        )
        if voice:
            return voice
        if raw_voice in provider_ids:
            return raw_voice
        return resolve_character_voice(provider, raw_voice, avoid=used)

    for raw in script.segments:
        text = clean_spoken_text(raw.text)
        if not text:
            continue
        speaker = (raw.speaker or "NARRATOR").strip().upper()
        if speaker in NARRATOR_NAMES:
            speaker = "NARRATOR"
            voice = narrator
        elif single_narrator:
            voice = narrator
        else:
            voice = speaker_voice(speaker, raw.voice)
            used.add(voice)
        for chunk in split_sentences(text, 900):
            normalized.append(
                TTSSegment(
                    id=len(normalized) + 1,
                    speaker=speaker,
                    voice=voice,
                    text=chunk,
                    direction=(raw.direction or "")[:140],
                    pause_after_ms=min(max(raw.pause_after_ms, 80), 1800),
                    kind=raw.kind,
                )
            )
    if not normalized:
        normalized.append(
            TTSSegment(
                id=1,
                speaker="NARRATOR",
                voice=narrator,
                text=script.title or "This episode is still being prepared.",
            )
        )
    return TTSScript(title=script.title, segments=normalized)


def cast_voice_map(
    provider: str,
    characters: CharacterBible,
    overrides: dict[str, str] | None = None,
    *,
    single_narrator: bool = False,
) -> dict[str, str]:
    """Public helper used by the graph so the adapter and renderer agree."""
    return resolve_cast(
        provider,
        list(characters.characters),
        overrides or {},
        single_narrator=single_narrator,
    )


def voices_in_script(script: TTSScript) -> list[str]:
    return sorted({segment.voice for segment in script.segments if segment.voice})


# ------------------------------------------------------- script → spoken lines
@dataclass
class ScriptLine:
    """One spoken line of the written script, exactly as written."""

    speaker: str
    text: str
    hint: str = ""  # the writer's parenthetical, e.g. "Breath hitching"
    scene_break: bool = False  # a new scene starts before this line


def parse_script_lines(script: str) -> list[ScriptLine]:
    """Every line a listener should hear, in order, with the writer's exact words.

    Headings, scene markers and ``(SFX: …)`` cues are not spoken; a
    parenthetical acting note becomes the line's hint and is never read aloud.
    """
    lines: list[ScriptLine] = []
    pending_hint = ""
    scene_break = False
    for raw in one_line_speeches(script).splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or set(line) <= {"-", "*", "_", "="}:
            continue
        if line.startswith("["):
            scene_break = bool(lines)
            continue
        if line.startswith("(") and line.endswith(")"):
            note = line[1:-1].strip()
            pending_hint = "" if note.lower().startswith("sfx") else note[:120]
            continue
        match = SPEAKER_RE.match(line)
        speaker, text = (match.group(1).strip(), match.group(2)) if match else ("NARRATOR", line)
        hints = [
            note.strip()
            for note in _PARENTHETICAL.findall(text)
            if not note.strip().lower().startswith("sfx")
        ]
        text = clean_spoken_text(_PARENTHETICAL.sub(" ", text))
        if not text:
            continue
        upper = speaker.upper()
        lines.append(
            ScriptLine(
                speaker="NARRATOR" if upper in NARRATOR_NAMES else upper,
                text=text,
                hint=", ".join(filter(None, [pending_hint, *hints]))[:140],
                scene_break=scene_break,
            )
        )
        pending_hint = ""
        scene_break = False
    return lines


def segments_from_lines(
    lines: list[ScriptLine],
    directions: dict[int, tuple[str, int | None]] | None = None,
) -> list[TTSSegment]:
    """Segments carrying the script's words verbatim; only the delivery is directed."""
    directions = directions or {}
    segments: list[TTSSegment] = []
    for number, line in enumerate(lines, start=1):
        direction, pause = directions.get(number, ("", None))
        following = lines[number] if number < len(lines) else None
        default_pause = 1000 if following is not None and following.scene_break else 300
        segments.append(
            TTSSegment(
                id=number,
                speaker=line.speaker,
                text=line.text,
                direction=(direction or line.hint)[:140],
                pause_after_ms=default_pause if pause is None else max(80, min(pause, 1800)),
            )
        )
    return segments


def _spoken_name(speaker: str, characters: CharacterBible) -> str:
    """How the narrator says a speaker's name: first name when it is unambiguous."""
    by_label: dict[str, str] = {}
    firsts: dict[str, int] = {}
    for character in characters.characters:
        parts = character.name.split()
        if parts:
            firsts[parts[0].upper()] = firsts.get(parts[0].upper(), 0) + 1
    for character in characters.characters:
        parts = character.name.split()
        if not parts:
            continue
        short = parts[0] if firsts.get(parts[0].upper()) == 1 else character.name
        by_label[character.name.upper()] = short
        by_label[parts[0].upper()] = short
    if speaker in by_label:
        return by_label[speaker]
    return " ".join(word.capitalize() for word in speaker.split())


def announce_speakers(
    segments: list[TTSSegment], characters: CharacterBible
) -> list[TTSSegment]:
    """The narrator says who is about to speak whenever the speaker changes.

    Skipped when the narration just before already names that person
    ("…Mara says quietly.") so the name is never said twice in a row.
    """
    result: list[TTSSegment] = []
    last_character = ""
    for segment in segments:
        speaker = segment.speaker.upper()
        if speaker == "NARRATOR" or segment.kind != "line":
            result.append(segment)
            continue
        if speaker != last_character:
            name = _spoken_name(speaker, characters)
            previous = result[-1] if result else None
            already_named = (
                previous is not None
                and previous.speaker == "NARRATOR"
                and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", previous.text, re.IGNORECASE)
            )
            if not already_named:
                result.append(
                    TTSSegment(
                        speaker="NARRATOR",
                        text=f"{name}.",
                        direction="neutral, plain, brief",
                        pause_after_ms=150,
                        kind="announce",
                    )
                )
        last_character = speaker
        result.append(segment)
    for number, segment in enumerate(result, start=1):
        segment.id = number
    return result
