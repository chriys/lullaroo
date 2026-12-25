"""Episode Plotter — generates competing, production-ready outlines."""

from __future__ import annotations

from agents.base import (
    AgentContext,
    brief_block,
    characters_block,
    history_block,
    series_block,
    system_for,
)
from agents.demo import demo_outlines
from agents.storytelling import immersive
from memory.models import CharacterBible, EpisodeBrief, Outline, OutlineCandidates, SeriesBible

ROLE = "Episode Plotter"
DETAIL = """You build tight, propulsive outlines for audio drama. Audio has no camera, so
clarity and sound are your instruments. You escalate through decisions, not exposition, and
you land cliffhangers that recontextualise what came before rather than simply threatening."""


async def run(
    ctx: AgentContext,
    *,
    brief: EpisodeBrief,
    series: SeriesBible,
    characters: CharacterBible,
    history: list[dict],
    iteration: int,
    feedback: str,
    count: int,
    previous_outline: Outline | None = None,
) -> OutlineCandidates:
    if ctx.demo:
        return demo_outlines(
            brief=brief,
            series=series,
            characters=characters,
            history=history,
            iteration=iteration,
            feedback=feedback,
            count=count,
        )

    previous_block = ""
    if previous_outline is not None:
        previous_block = (
            "\n\nPREVIOUS WINNING OUTLINE (revise or replace it)\n"
            f"{previous_outline.model_dump_json(indent=2)}"
        )
    room = ""
    if immersive(brief):
        room = (
            "\n- This is an immersive audio novel: the narrator describes gestures, looks and "
            "atmosphere\n  throughout. Plan fewer events, each with something "
            "precise to see and feel,\n  so every moment has the time to be lived."
        )
    user = f"""SERIES BIBLE
{series_block(series)}

CHARACTER BIBLE
{characters_block(characters)}

EPISODE BRIEF
{brief_block(brief)}

PRODUCED EPISODE HISTORY
{history_block(history)}

{feedback and "REVISION NOTES FROM THE QUALITY DESK" + chr(10) + feedback or ""}
Attempt {iteration}. Produce {count} genuinely distinct candidate outlines.{previous_block}

TASK
- Each candidate must work as a standalone episode while advancing the season.
- {"4–6" if room else "5–7"} beats, each with a concrete action and a turn. No beat may be pure atmosphere.
- Beat minutes must sum to roughly {brief.target_length_minutes} minutes.
- The hook is the first 30 seconds and must create a question the listener cannot leave.
- The cliffhanger must be a reversal or revelation, not a threat or a cut to black.
- Threads planted/resolved must reconcile with the brief's open threads and the history.
- Do not introduce major characters absent from the character bible. Do not contradict canon.
- Candidates should differ in structure or angle, not just surface detail.{room}"""
    return await ctx.llm.generate_json(
        node="episode_plotter",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=OutlineCandidates,
        temperature=0.9,
        max_tokens=5000,
    )
