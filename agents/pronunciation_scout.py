"""Pronunciation Scout — flags names a narrator voice is likely to say wrong.

Suggestions are proposals only: the store keeps them out of the audio until the
director accepts or locks them, and never re-suggests a word that was removed.
"""

from __future__ import annotations

import re

from agents.base import AgentContext, system_for
from core.pronunciation import term_key
from memory.models import CharacterBible, PronunciationScan, PronunciationSuggestion, SeriesBible

ROLE = "Pronunciation Scout"
DETAIL = """You prepare scripts for a text-to-speech narrator. You spot the words a voice
engine is likely to mispronounce — unusual names, invented words, foreign or archaic
spellings, place names, ambiguous stress — and write each as a plain-English respelling a
voice will read correctly, with the stressed syllable in capitals (e.g. Siobhan → SHIV-awn).
You never respell ordinary English words, and you leave alone any name a voice would
already say right."""

MAX_SUGGESTIONS = 8

DETAIL_FR = """You prepare French scripts for a text-to-speech narrator speaking French. You
spot the words a French voice is likely to mispronounce — foreign or invented names,
English words inside French text, abbreviations, place names, liaisons a voice would miss —
and write each as a respelling a French voice will read correctly, using French spelling
conventions (e.g. Siobhan → Chivonne, Leicester → Lesteur). You never respell ordinary
French words, and you leave alone any name a French voice would already say right."""


def _in_script(term: str, script: str) -> bool:
    pattern = r"(?<!\w)" + re.escape(term).replace(r"\ ", r"\s+") + r"(?!\w)"
    return re.search(pattern, script, re.IGNORECASE) is not None


def keep(
    suggestions: list[PronunciationSuggestion], script: str, skip: set[str]
) -> list[PronunciationSuggestion]:
    """Only words that are in the script, new to the lexicon, and actually respelled."""
    kept: list[PronunciationSuggestion] = []
    seen = set(skip)
    for suggestion in suggestions:
        key = term_key(suggestion.term)
        say_as = " ".join(suggestion.say_as.split())
        if (
            not key
            or key in seen
            or not say_as
            or say_as.casefold() == key
            or len(suggestion.term) > 80
            or len(say_as) > 160
            or not _in_script(suggestion.term, script)
        ):
            continue
        seen.add(key)
        kept.append(suggestion)
        if len(kept) >= MAX_SUGGESTIONS:
            break
    return kept


async def run(
    ctx: AgentContext,
    *,
    series: SeriesBible,
    characters: CharacterBible,
    script: str,
    skip: set[str],
) -> list[PronunciationSuggestion]:
    # Demo mode has no model to judge pronunciation; it suggests nothing.
    if ctx.demo or not script.strip():
        return []

    french = series.language == "fr"
    names = ", ".join(character.name for character in characters.characters) or "none"
    skipped = ", ".join(sorted(skip)) or "none"
    user = f"""SERIES: {series.title}
CHARACTER NAMES: {names}
ALREADY HANDLED — never suggest these: {skipped}

SCRIPT
{script}

TASK
Return {{"suggestions": [...]}} with at most {MAX_SUGGESTIONS} entries, only for words in
this script that a text-to-speech voice is likely to mispronounce.
- term: the word or name exactly as written in the script.
- say_as: {"a respelling in French spelling conventions, as a French voice would read it" if french else "a plain-English respelling with the stressed syllable in capitals"}.
  Letters, spaces and hyphens only — no IPA.
- reason: one short phrase on what a voice would get wrong.
Return an empty list when every word is safe. Do not include speaker labels, SFX notes
or ordinary {"French" if french else "English"} words."""
    scan = await ctx.llm.generate_json(
        node="pronunciation_scout",
        system=system_for(ROLE, DETAIL_FR if french else DETAIL),
        user=user,
        schema=PronunciationScan,
        temperature=0.2,
        max_tokens=1500,
    )
    return keep(scan.suggestions, script, skip)
