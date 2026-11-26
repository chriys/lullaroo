"""Outline Critic — the hard marker that decides whether an outline ships."""

from __future__ import annotations

from agents.base import AgentContext, brief_block, series_block, system_for
from agents.demo import demo_outline_review
from memory.models import EpisodeBrief, Outline, OutlineReview, SeriesBible

ROLE = "Outline Critic"
DETAIL = """You are the development editor. You mark hard. An 8+ means the outline is ready to
be written into a paid production; most outlines are not. You reward causal escalation,
distinct voices, a cliffhanger that reframes the episode, and faithful use of canon. You
punish coincidence, unmotivated reversals, repeating a previous episode, and scenes that
exist only to deliver information."""


async def run(
    ctx: AgentContext,
    *,
    brief: EpisodeBrief,
    series: SeriesBible,
    candidates: list[Outline],
    iteration: int,
) -> OutlineReview:
    if ctx.demo:
        return demo_outline_review(candidates, iteration)

    candidate_json = "\n\n".join(
        f"CANDIDATE {index}\n{outline.model_dump_json(indent=2)}"
        for index, outline in enumerate(candidates)
    )
    user = f"""SERIES BIBLE
{series_block(series)}

EPISODE BRIEF
{brief_block(brief)}

CANDIDATES
{candidate_json}

TASK
Score every candidate from 0–10 on hook, tension, continuity, formula fit, cliffhanger and
pacing. Overall is your weighted professional judgement, not a naive average.
- 9–10: exceptional, would commission immediately.
- 8–8.9: producible with minor notes.
- 6–7.9: promising but structurally compromised.
- Below 6: do not write this.
Pick one winner even if the scores are low.
If every score is below 8, feedback must tell the plotter exactly how to repair the central
structural problem, not how to add flourish."""
    return await ctx.llm.generate_json(
        node="outline_critic",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=OutlineReview,
        temperature=0.2,
        max_tokens=3000,
    )
