"""Short voice samples, so a director can hear a narrator before choosing it.

Each sample is spoken once and kept on disk, keyed by everything that
changes the sound (provider, model, voice, language, text). Playing it
again, by anyone, costs no voice credit.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from core.language import normalize_language

SAMPLE_LINES: dict[str, str] = {
    "en": (
        "The night gate opened at midnight. Nobody remembered locking it, "
        "and tonight, someone was waiting on the other side."
    ),
    "fr": (
        "La grille s'est ouverte à minuit. Personne ne se souvenait de l'avoir fermée, "
        "et ce soir, quelqu'un attendait de l'autre côté."
    ),
}


def sample_text(language: str | None, text: str | None = None) -> str:
    """The line to speak: the director's own, or the sample for the language."""
    custom = " ".join((text or "").split())
    return custom or SAMPLE_LINES[normalize_language(language)]


def sample_path(
    data_dir: Path, *, provider: str, model: str, voice: str, language: str, text: str
) -> Path:
    """Where the sample for these exact settings lives."""
    key = "\n".join((provider, model, voice, normalize_language(language), text))
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
    return data_dir / "voice-samples" / f"{digest}.mp3"
