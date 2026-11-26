"""Deterministic cleanup shared by the style adapter and the demo engine."""

from __future__ import annotations

import re

from memory.models import TTS_VOICES, CharacterBible, TTSScript, TTSSegment

NARRATOR_NAMES = {"NARRATOR", "NARRATION", "NARRATIVE", "VOICE OVER", "V.O.", "ANNOUNCER"}
NON_NARRATOR_VOICES = tuple(voice for voice in TTS_VOICES if voice != "onyx")
SPEAKER_RE = re.compile(r"^([A-Z][A-Z0-9 .'\-]{1,34}):\s*(.+)$")


def clean_spoken_text(text: str) -> str:
    cleaned = re.sub(r"[*_`#>]+", "", text)
    cleaned = re.sub(r"\[[^\]]{0,120}\]", " ", cleaned)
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


def normalize_tts_script(script: TTSScript, characters: CharacterBible) -> TTSScript:
    """Guarantee legal voices, clean text, sequential ids and sane pauses."""
    voice_by_name = {
        character.name.upper(): character.voice for character in characters.characters
    }
    fallback_index = 0
    normalized: list[TTSSegment] = []
    for raw in script.segments:
        text = clean_spoken_text(raw.text)
        if not text:
            continue
        speaker = (raw.speaker or "NARRATOR").strip().upper()
        if speaker in NARRATOR_NAMES:
            speaker = "NARRATOR"
            voice = "onyx"
        else:
            voice = voice_by_name.get(speaker, raw.voice)
            if voice not in NON_NARRATOR_VOICES:
                voice = NON_NARRATOR_VOICES[fallback_index % len(NON_NARRATOR_VOICES)]
                fallback_index += 1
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
                voice="onyx",
                text=script.title or "This episode is still being prepared.",
            )
        )
    return TTSScript(title=script.title, segments=normalized)
