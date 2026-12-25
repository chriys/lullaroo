"""Translate a series' bible and characters into another language.

The text is flattened into numbered strings (``b.title``, ``c.2.desire``),
translated in chunks, and put back in place by key. The model never
rewrites the structure, so ids, names, scores and settings cannot drift,
and anything it skips keeps its original text.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from pydantic import BaseModel, Field

from agents.base import AgentContext, dump, system_for
from core.language import language, language_scope
from memory.models import CharacterBible, SeriesBible

logger = logging.getLogger("lullaroo.translate")

# Story text a listener or writer reads. Left out on purpose: ids, names,
# ratings, settings, casting archetypes, and image prompts
# (visual_signature, visual_prompt), which image models read best in English.
BIBLE_TEXT = (
    "title",
    "logline",
    "premise",
    "genre",
    "tone",
    "audience",
    "platform",
    "format",
    "season_question",
    "episode_loop",
    "voice_signature",
    "content_notes",
    "release_cadence",
)
BIBLE_LISTS = ("tropes", "world_rules", "season_arc", "motifs", "continuity_ledger")
CHARACTER_TEXT = ("role", "archetype", "speech_patterns", "desire", "fear", "secret", "arc_state")
CHARACTER_LISTS = ("history",)

CHUNK_CHARS = 5000
PARALLEL_CHUNKS = 3

ROLE = "SERIES TRANSLATOR"
DETAIL = """You translate the bible of a serialized audio drama for a new audience.
- Translate every value into the target language, naturally and idiomatically,
  as a native story editor would write it. Keep meaning, tone and register.
- Keep every key exactly as given. Return every key you received.
- Never translate character names, place names or invented proper nouns.
- Do translate the series title (b.title) and episode titles, as a publisher
  would for a local release, unless the title is only a name.
- Keep labels such as "Ep 3:" at the start of a line, translated to the
  target language's usual abbreviation.
- Do not add, drop or explain anything. Output only the JSON object."""


class TranslatedStrings(BaseModel):
    items: dict[str, str] = Field(description="the same keys, each value translated")


def flatten(bible: SeriesBible, characters: CharacterBible) -> dict[str, str]:
    """Every translatable string, keyed by where it lives."""
    items: dict[str, str] = {}

    def add(key: str, value: Any) -> None:
        if isinstance(value, str) and value.strip():
            items[key] = value

    for field in BIBLE_TEXT:
        add(f"b.{field}", getattr(bible, field))
    for field in BIBLE_LISTS:
        for index, value in enumerate(getattr(bible, field)):
            add(f"b.{field}.{index}", value)
    # Paragraph by paragraph, so a long story still fits in small calls.
    for index, paragraph in enumerate(bible.source_story.split("\n")):
        add(f"b.source_story.{index}", paragraph)
    for c_index, character in enumerate(characters.characters):
        for field in CHARACTER_TEXT:
            add(f"c.{c_index}.{field}", getattr(character, field))
        for field in CHARACTER_LISTS:
            for index, value in enumerate(getattr(character, field)):
                add(f"c.{c_index}.{field}.{index}", value)
        for other, dynamic in character.relationships.items():
            add(f"c.{c_index}.rel.{other}", dynamic)
    for index, value in enumerate(characters.dynamics):
        add(f"d.{index}", value)
    return items


def apply(
    bible: SeriesBible, characters: CharacterBible, translated: dict[str, str]
) -> tuple[SeriesBible, CharacterBible]:
    """Copies of the bibles with each translated string put back by key."""
    bible = bible.model_copy(deep=True)
    characters = characters.model_copy(deep=True)

    def get(key: str, original: str) -> str:
        value = translated.get(key)
        return value.strip() if isinstance(value, str) and value.strip() else original

    for field in BIBLE_TEXT:
        setattr(bible, field, get(f"b.{field}", getattr(bible, field)))
    for field in BIBLE_LISTS:
        values = getattr(bible, field)
        setattr(bible, field, [get(f"b.{field}.{i}", v) for i, v in enumerate(values)])
    paragraphs = bible.source_story.split("\n")
    bible.source_story = "\n".join(
        get(f"b.source_story.{i}", paragraph) for i, paragraph in enumerate(paragraphs)
    )
    for c_index, character in enumerate(characters.characters):
        for field in CHARACTER_TEXT:
            setattr(character, field, get(f"c.{c_index}.{field}", getattr(character, field)))
        for field in CHARACTER_LISTS:
            values = getattr(character, field)
            setattr(
                character, field, [get(f"c.{c_index}.{field}.{i}", v) for i, v in enumerate(values)]
            )
        character.relationships = {
            other: get(f"c.{c_index}.rel.{other}", dynamic)
            for other, dynamic in character.relationships.items()
        }
    characters.dynamics = [get(f"d.{i}", v) for i, v in enumerate(characters.dynamics)]
    return bible, characters


def chunks(items: dict[str, str], limit: int = CHUNK_CHARS) -> list[dict[str, str]]:
    """Groups small enough for one reliable call, in their original order."""
    groups: list[dict[str, str]] = []
    current: dict[str, str] = {}
    size = 0
    for key, value in items.items():
        if current and size + len(value) > limit:
            groups.append(current)
            current, size = {}, 0
        current[key] = value
        size += len(value) + len(key)
    if current:
        groups.append(current)
    return groups


async def _translate_chunk(
    ctx: AgentContext, chunk: dict[str, str], *, target: str, series_title: str
) -> dict[str, str]:
    name = language(target).english_name
    user = f"""TARGET LANGUAGE: {name}
SERIES: {series_title}

Translate every value below into {name}. Return {{"items": {{...}}}} with the same keys.

{dump({"items": chunk})}"""
    result = await ctx.llm.generate_json(
        node="series_translator",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=TranslatedStrings,
        temperature=0.3,
        max_tokens=8000,
    )
    missing = [key for key in chunk if key not in result.items]
    if missing:
        logger.warning("translator skipped %d of %d strings", len(missing), len(chunk))
    return {key: value for key, value in result.items.items() if key in chunk}


async def run(
    ctx: AgentContext,
    *,
    bible: SeriesBible,
    characters: CharacterBible,
    target: str,
) -> tuple[SeriesBible, CharacterBible]:
    """Translated copies of the bibles, set to speak ``target``."""
    items = flatten(bible, characters)
    gate = asyncio.Semaphore(PARALLEL_CHUNKS)

    async def one(chunk: dict[str, str]) -> dict[str, str]:
        async with gate:
            return await _translate_chunk(ctx, chunk, target=target, series_title=bible.title)

    with language_scope(target):
        parts = await asyncio.gather(*(one(chunk) for chunk in chunks(items)))
    translated: dict[str, str] = {}
    for part in parts:
        translated.update(part)
    new_bible, new_characters = apply(bible, characters, translated)
    new_bible.language = target  # type: ignore[assignment]
    return new_bible, new_characters
