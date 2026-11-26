"""Continuity Checker — canon police and audio-logic inspector."""

from __future__ import annotations

from agents.base import (
    AgentContext,
    brief_block,
    characters_block,
    history_block,
    series_block,
    system_for,
)
from agents.demo import demo_continuity
from memory.models import (
    CharacterBible,
    ContinuityReport,
    EpisodeBrief,
    Outline,
    SeriesBible,
)

ROLE = "Continuity Checker"
DETAIL = """You are the continuity editor. You protect canon, timeline, physical blocking,
and audio logic. You do not rewrite for taste. You find factual contradictions a listener
could catch, plus promises the episode makes and forgets. A high or medium issue blocks the
script; low issues are advisory."""


async def run(
    ctx: AgentContext,
    *,
    brief: EpisodeBrief,
    series: SeriesBible,
    characters: CharacterBible,
    history: list[dict],
    outline: Outline,
    script: str,
) -> ContinuityReport:
    if ctx.demo:
        return demo_continuity(script)

    user = f"""SERIES BIBLE
{series_block(series)}

CHARACTER BIBLE
{characters_block(characters)}

PRODUCED EPISODE HISTORY
{history_block(history)}

EPISODE BRIEF
{brief_block(brief)}

APPROVED OUTLINE
{outline.model_dump_json(indent=2)}

SCRIPT
{script}

TASK
Audit the script for:
1. Canon contradictions — facts, names, places, injuries, weather, time of day.
2. Timeline errors — travel time, the causeway/tide logic, who knows what when.
3. Audio logic — a character reacting to something they cannot see or hear, overlapping
   action that cannot be staged, sound cues that contradict the scene.
4. Voice bleed — a line that could be said by any character, or by the wrong one.
5. Dropped promises — a planted question that the outline resolves but the script forgets.
Set passed=false if any high or medium issue remains.
Every issue needs a concrete fix the optimizer can apply without changing the plot.
Ignore prose taste. Return the report."""
    return await ctx.llm.generate_json(
        node="continuity_checker",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=ContinuityReport,
        temperature=0.1,
        max_tokens=3000,
    )
