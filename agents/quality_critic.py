"""Quality Critic — final QC on the polished script."""

from __future__ import annotations

from agents.base import AgentContext, brief_block, series_block, system_for
from agents.demo import demo_critic
from agents.storytelling import TARGET_SHARE, immersive, narrator_share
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

    style = ""
    if immersive(brief):
        style = f"""
STORYTELLING
This is an immersive audio novel: the narrator should speak {TARGET_SHARE} of the words and
keep gestures, looks and emotional atmosphere in view all along. Measured here:
{narrator_share(script):.0%}. Judge whether the listener can see every scene without an image. Do not
mark down rich narration as slow; do mark down captions, clichés, repeated images, emotions
that are named instead of shown, and long exchanges of dialogue with nothing to see.
"""
    user = f"""SERIES BIBLE (tone and canon)
{series_block(series)}

EPISODE BRIEF
{brief_block(brief)}

APPROVED OUTLINE
{outline.model_dump_json(indent=2)}

POLISHED SCRIPT
{script}
{style}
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
