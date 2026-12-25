"""Engagement Optimizer — retention rewrite that also applies continuity fixes."""

from __future__ import annotations

from agents.base import AgentContext, brief_block, system_for
from agents.demo import demo_polished
from agents.storytelling import TARGET_SHARE, immersive, narrator_share, too_thin
from core.logging import get_logger
from core.utils import word_count
from memory.models import ContinuityReport, EpisodeBrief, Outline

logger = get_logger("lullaroo.agents.engagement")
ROLE = "Engagement Optimizer"
DETAIL = """You are a retention editor for serialised audio fiction. You do not add plot.
You remove drag, sharpen turns, vary rhythm, and make every scene end on a reason to keep
listening. You preserve the writer's voice and every canonical fact."""


async def run(
    ctx: AgentContext,
    *,
    brief: EpisodeBrief,
    outline: Outline,
    script: str,
    continuity: ContinuityReport,
) -> str:
    if ctx.demo:
        return demo_polished(script)

    issues = "\n".join(
        f"- [{issue.severity}] {issue.where}: {issue.issue} → {issue.fix}"
        for issue in continuity.issues
    ) or "No continuity issues reported."
    novel = immersive(brief)
    # In an immersive episode the narration is the first thing a "tightening" removes.
    floor = 0.88 if novel else 0.72
    narration_rule = (
        f"""- This is an immersive audio novel: the narrator speaks {TARGET_SHARE} of the words.
  Descriptions of gestures, looks, places and emotional atmosphere are the experience, not
  filler. Sharpen them, replace vague ones with precise ones; never thin them out.
- Do not add scenes or characters, nor narration that explains what a line meant."""
        if novel
        else "- Do not add scenes, characters, or narration that explains the subtext."
    )
    user = f"""EPISODE BRIEF
{brief_block(brief)}

APPROVED OUTLINE
{outline.model_dump_json(indent=2)}

CONTINUITY REPORT
Passed: {continuity.passed}
Summary: {continuity.summary}
Issues:
{issues}

SCRIPT
{script}

TASK
Return the complete revised script. No commentary, no markdown fences, no change log.
- Apply every continuity fix.
- Strengthen the first 30 seconds: a concrete image or line that creates a question.
- Cut filler, repeated information, and any line that restates an emotion already played.
- Vary scene length; end scenes on turns, not wind-downs.
- Make the cliffhanger inevitable in retrospect and unbearable in the moment.
- Preserve every plot event, character, canonical detail and the script format.
- Keep the spoken length within 8% of the draft.
{narration_rule}
Start with the # title line."""
    revised = await ctx.llm.generate_text(
        node="engagement_optimizer",
        system=system_for(ROLE, DETAIL),
        user=user,
        temperature=0.6,
        max_tokens=8000,
    )
    cleaned = revised.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
        cleaned = cleaned.rsplit("```", 1)[0].strip()
    if word_count(cleaned) < word_count(script) * floor:
        logger.warning(
            "optimizer returned a suspiciously short script (%d vs %d words); using a retry",
            word_count(cleaned),
            word_count(script),
        )
        retry = await ctx.llm.generate_text(
            node="engagement_optimizer",
            system=system_for(ROLE, DETAIL),
            user=user
            + "\n\nYour previous attempt cut too much material. Return the COMPLETE "
            "script, preserving all scenes and plot events while applying the notes.",
            temperature=0.5,
            max_tokens=8000,
        )
        retry_clean = retry.strip()
        if retry_clean.startswith("```"):
            retry_clean = retry_clean.split("\n", 1)[1] if "\n" in retry_clean else retry_clean
            retry_clean = retry_clean.rsplit("```", 1)[0].strip()
        if word_count(retry_clean) >= word_count(script) * floor:
            cleaned = retry_clean
        else:
            # A somewhat shorter script with its continuity repaired beats a broken one.
            best = max(cleaned, retry_clean, key=word_count)
            if not continuity.issues or word_count(best) < word_count(script) * 0.72:
                logger.warning("optimizer retry also too short; keeping original script")
                return script
            cleaned = best
    if too_thin(brief, cleaned) and not too_thin(brief, script):
        logger.warning(
            "optimizer cut the narration (%.0f%% to %.0f%%); keeping the writer's script",
            narrator_share(script) * 100,
            narrator_share(cleaned) * 100,
        )
        return script
    return cleaned.rstrip() + "\n"
