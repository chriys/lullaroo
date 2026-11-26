"""Quality Critic — final QC on the polished script."""

from __future__ import annotations

from agents.base import AgentContext, brief_block, series_block, system_for
from agents.demo import demo_critic
from memory.models import CriticReport, EpisodeBrief, Outline, SeriesBible

ROLE = "Quality Critic"
DETAIL = """You are the executive producer running final QC. You mark hard and you mark
specifically. You judge the episode as a listener would experience it once, at night,
with headphones. You reward causal tension, distinct voices, earned emotion and a cliffhanger
that changes the meaning of the episode. You block work that is competent but inert."""


async def run(
    ctx: AgentContext,
    *,
    brief: EpisodeBrief,
    series: SeriesBible,
    outline: Outline,
    script: str,
) -> CriticReport:
    if ctx.demo:
        return demo_critic(script, brief.target_words)

    user = f"""SERIES BIBLE (tone and canon)
{series_block(series)}

EPISODE BRIEF
{brief_block(brief)}

APPROVED OUTLINE
{outline.model_dump_json(indent=2)}

POLISHED SCRIPT
{script}

TASK
Score the script 0–10 on pacing, tension, dialogue, emotional payoff, continuity and
cliffhanger. Overall is your professional judgement of the finished listening experience.
- Set passed=true only if overall >= 8.0 and no dimension is below 6.5.
- 9+ means you would ship it unchanged. Reserve it.
- strengths and improvements must cite specific scenes or lines.
- If it fails, feedback must be a concrete rewrite brief for the Script Writer: what to
  cut, what to escalate, which beat is missing, how the cliffhanger should land.
Return the report."""
    return await ctx.llm.generate_json(
        node="quality_critic",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=CriticReport,
        temperature=0.2,
        max_tokens=3000,
    )
