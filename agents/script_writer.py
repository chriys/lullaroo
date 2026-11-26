"""Script Writer — turns an approved outline into a production script."""

from __future__ import annotations

from agents.base import (
    AgentContext,
    brief_block,
    characters_block,
    series_block,
    system_for,
)
from agents.demo import demo_script
from memory.models import CharacterBible, EpisodeBrief, Outline, SeriesBible

ROLE = "Script Writer"
DETAIL = """You are a professional audio dramatist. You write scenes as pressure systems:
someone wants something, someone blocks it, and every line changes the balance. You write
for the ear — clear attributions, distinct rhythms, sound that replaces camera. You obey the
outline and the bibles exactly, and you make the cliffhanger land as a physical event."""

FORMAT = """FORMAT CONTRACT
# EPISODE TITLE
## COLD OPEN
[SCENE 1 — INT./EXT. LOCATION — TIME]
(SFX: one precise sound cue)
NARRATOR: ...
CHARACTER NAME: ...
(parenthetical performance note used sparingly)

- Use ## only for major movements. Use [SCENE n — ...] for scene headers.
- Dialogue attribution is always the character's name in capitals, followed by a colon.
- Sound cues are one line, present tense, specific. No music licensing notes.
- No markdown bold/italics, no tables, no casting notes, no voice descriptions.
- The narrator is a presence, not a summary machine: use sparingly for time, weather,
  and what cannot be heard.
- Every scene must be playable with eyes closed."""


def _tidy(text: str, title: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
        cleaned = cleaned.rsplit("```", 1)[0].strip()
    if not cleaned.startswith("#"):
        cleaned = f"# {title}\n\n{cleaned}"
    return cleaned.rstrip() + "\n"


async def run(
    ctx: AgentContext,
    *,
    brief: EpisodeBrief,
    series: SeriesBible,
    characters: CharacterBible,
    outline: Outline,
    outline_markdown: str = "",
    feedback: str = "",
    previous_script: str = "",
) -> str:
    if ctx.demo:
        return demo_script(
            brief=brief,
            series=series,
            characters=characters,
            outline=outline,
            feedback=feedback,
        )

    target = brief.target_words
    revision = ""
    if previous_script and feedback:
        revision = f"""
REVISION TASK
The draft below was rejected. Rewrite it completely, applying this feedback:
{feedback}

PREVIOUS DRAFT
{previous_script}
"""
    user = f"""SERIES BIBLE
{series_block(series)}

CHARACTER BIBLE
{characters_block(characters)}

EPISODE BRIEF
{brief_block(brief)}

APPROVED OUTLINE
{outline_markdown or outline.model_dump_json(indent=2)}

TARGET: {target} spoken words (±10%) — roughly {brief.target_length_minutes} minutes at 150 wpm.

{FORMAT}
{revision}
TASK
Write the complete script for this episode.
- Follow the approved outline beat for beat. Do not add major plot turns or characters.
- Obey the bibles: every character sounds like their speech_patterns, not like each other.
- The cold open must land its question inside the first 45 seconds.
- Escalate through choices and costs. Cut any exchange that does not change something.
- Use silence, interruption, and sound. Avoid long expository monologues.
- End on the outline's cliffhanger exactly. The final spoken line must detonate.
Return only the finished script, starting with the # title line."""
    text = await ctx.llm.generate_text(
        node="script_writer",
        system=system_for(ROLE, DETAIL),
        user=user,
        temperature=0.85,
        max_tokens=8000,
    )
    return _tidy(text, outline.title)
