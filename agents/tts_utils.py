"""Deterministic cleanup and casting shared by the voice adapter and demo engine."""

from __future__ import annotations

import re

from core.voices import (
    default_narrator_voice,
    provider_spec,
    resolve_cast,
    resolve_character_voice,
)
from memory.models import CharacterBible, TTSScript, TTSSegment

NARRATOR_NAMES = {"NARRATOR", "NARRATION", "NARRATIVE", "VOICE OVER", "V.O.", "ANNOUNCER"}
SPEAKER_RE = re.compile(r"^([A-Z][A-Z0-9 .'\-]{1,34}):\s*(.+)$")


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
