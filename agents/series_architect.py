"""Series Architect — guardian of the season's canonical spine."""

from __future__ import annotations

from agents.base import AgentContext, brief_block, history_block, series_block, system_for
from agents.demo import demo_series
from memory.models import EpisodeBrief, SeriesBible

ROLE = "Series Architect"
DETAIL = """You own the canonical series bible: premise, world rules, season arc, motifs and the
continuity ledger. You think in season-level consequences, not scene-level beats. You write
with restraint — this is a working document for other professionals, not marketing copy."""


async def run(
    ctx: AgentContext, *, brief: EpisodeBrief, bible: SeriesBible, history: list[dict]
) -> SeriesBible:
    if ctx.demo:
        return demo_series(brief, bible, history)

    user = f"""CURRENT SERIES BIBLE
{series_block(bible)}

EPISODE BRIEF
{brief_block(brief)}

PRODUCED EPISODE HISTORY
{history_block(history)}

TASK
Update the series bible for the episode about to be produced.
- Preserve every established fact. Never silently rename characters, places or rules.
- Preserve the series engine and show metadata: engine_id, audience, platform, format,
  season_question, episode_loop, tropes, visual_signature, voice_signature,
  content_notes, target_length_minutes, season_length, release_cadence, heat, tension,
  humour and rating. Do not replace them with generic defaults.
- If the bible is empty or unformed, establish: title, logline, premise, genre, tone,
  4–6 testable world rules, a 6–8 beat season arc, and 3–5 motifs that fit the brief.
- Extend the season arc only where the brief requires it. Keep existing beats intact.
- Do not add to the continuity ledger; the production system appends to it after an
  episode ships.
- World rules must be constraints a writer can violate or honour. No vague vibes.
- Leave source_story out of your answer.
- Return the complete updated bible."""
    return await ctx.llm.generate_json(
        node="series_architect",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=SeriesBible,
        temperature=0.4,
        max_tokens=2800,
    )
