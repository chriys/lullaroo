"""Pronunciation lexicon: how the narrator must say a word, applied at render time.

The director writes ``say_as`` as a plain respelling ("Thorne" → "Thorn",
"Siobhan" → "Shiv-awn"). Respelling works on every provider, unlike SSML
phonemes, and only touches the text sent to the voice: scripts and
transcripts keep the real spelling.
"""

from __future__ import annotations

import re

MAX_TERM_LENGTH = 80
MAX_SAY_AS_LENGTH = 160


def term_key(term: str) -> str:
    """Case- and spacing-insensitive identity of a term."""
    return " ".join((term or "").split()).casefold()


def _pattern(terms: list[str]) -> re.Pattern[str]:
    # Longest first so "Mara Voss" wins over "Mara"; whole words only.
    ordered = sorted({term for term in terms if term.strip()}, key=len, reverse=True)
    escaped = "|".join(re.escape(term).replace(r"\ ", r"\s+") for term in ordered)
    return re.compile(rf"(?<!\w)(?:{escaped})(?!\w)", re.IGNORECASE)


def apply_pronunciations(text: str, lexicon: dict[str, str]) -> tuple[str, int]:
    """Replace every lexicon term in ``text`` with its respelling.

    Returns the spoken text and how many replacements were made.
    """
    entries = {term_key(term): say_as for term, say_as in lexicon.items() if term_key(term)}
    if not text or not entries:
        return text, 0
    pattern = _pattern(list(lexicon))
    count = 0

    def swap(match: re.Match[str]) -> str:
        nonlocal count
        replacement = entries.get(term_key(match.group(0)))
        if replacement is None:
            return match.group(0)
        count += 1
        return replacement

    return pattern.sub(swap, text), count
