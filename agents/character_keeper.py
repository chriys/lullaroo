"""Character Bible Keeper — keeps voices distinct and secrets load-bearing."""

from __future__ import annotations

from agents.base import AgentContext, brief_block, characters_block, series_block, system_for
from agents.demo import demo_characters
from memory.models import CharacterBible, EpisodeBrief, SeriesBible

ROLE = "Character Bible Keeper"
DETAIL = """You guard the cast: identity, voice, desire, fear, secrets and relationships.
You keep characters consistent across episodes and make sure every speaking role can be
distinguished by ear alone. You never give a character a secret the season cannot pay off."""


async def run(
    ctx: AgentContext,
    *,
    brief: EpisodeBrief,
    series: SeriesBible,
    characters: CharacterBible,
    outline_markdown: str,
) -> CharacterBible:
    if ctx.demo:
        return demo_characters(brief, series, characters, outline_markdown)

    user = f"""SERIES BIBLE
{series_block(series)}

CURRENT CHARACTER BIBLE
{characters_block(characters)}

EPISODE BRIEF
{brief_block(brief)}

APPROVED OUTLINE (canonical for this episode)
{outline_markdown}

TASK
Return the complete character bible required to write this approved episode.
- Keep every existing character id, name, voice and secret stable.
- Add a character only when the approved outline genuinely needs a new speaking role.
  Minor offstage figures may be referenced without entries.
- Give every character a distinct casting archetype from this set: warm-female,
  bright-female, smoky-female, youthful-female, gravel-female, warm-male, deep-male,
  crisp-male, gravel-male, youthful-male. Never use neutral for a character.
- speech_patterns must describe rhythm and vocabulary, not accent stereotypes.
- Update arc_state so it reflects the start of THIS episode.
- Keep relationships symmetric and specific. Include every pair that shares a scene.
- visual_prompt must describe a reusable cinematic look (age, wardrobe, light, palette).
- Return the complete bible, not a diff."""
    return await ctx.llm.generate_json(
        node="character_keeper",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=CharacterBible,
        temperature=0.4,
        max_tokens=3600,
    )
