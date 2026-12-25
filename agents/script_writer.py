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
from agents.storytelling import (
    CINEMA_NARRATOR,
    IMMERSIVE_CRAFT,
    IMMERSIVE_NARRATOR,
    MIN_LENGTH,
    MIN_SHARE,
    TARGET_SHARE,
    immersive,
    narrator_share,
    too_thin,
)
from core.logging import get_logger
from core.utils import word_count
from memory.models import CharacterBible, EpisodeBrief, Outline, SeriesBible

logger = get_logger("lullaroo.agents.writer")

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
{narrator}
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

    novel = immersive(brief)
    layout = FORMAT.replace("{narrator}", IMMERSIVE_NARRATOR if novel else CINEMA_NARRATOR)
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

{layout}
{IMMERSIVE_CRAFT if novel else ""}
{revision}
TASK
Write the complete script for this episode.
- Follow the approved outline beat for beat. Do not add major plot turns or characters.
- Obey the bibles: every character sounds like their speech_patterns, not like each other.
- The cold open must land its question inside the first 45 seconds.
- Escalate through choices and costs. Cut any exchange that does not change something.
- Use silence, interruption, and sound. Avoid long expository monologues{
    " by characters" if novel else ""}.
- End on the outline's cliffhanger exactly. The final spoken line must detonate.
Return only the finished script, starting with the # title line."""
    text = await ctx.llm.generate_text(
        node="script_writer",
        system=system_for(ROLE, DETAIL),
        user=user,
        temperature=0.85,
        max_tokens=8000,
    )
    script = _tidy(text, outline.title)
    short = word_count(script) < target * MIN_LENGTH
    if novel and (short or too_thin(brief, script)):
        script = await _deepen(ctx, script, target, outline.title)
    return script


async def _deepen(ctx: AgentContext, script: str, target: int, title: str) -> str:
    """One pass that gives an immersive episode the narration its draft lacks."""
    share, words = narrator_share(script), word_count(script)
    logger.info("narrator %.0f%%, %d/%d words; deepening the draft", share * 100, words, target)
    user = f"""{FORMAT.replace("{narrator}", IMMERSIVE_NARRATOR)}

{IMMERSIVE_CRAFT}

DRAFT
{script}

TASK
This draft has {words} words for a target of {target}, and the narrator speaks {share:.0%} of
them; the target is {TARGET_SHARE}. It needs to be lived more fully.
Return the complete script again, as an immersive audio novel.
- Add narration between and around the lines of dialogue, everywhere, as described above.
- Keep every scene, event, sound cue and the ending. Add no plot and no character.
- Keep the strongest dialogue word for word; cut or turn into narration what is only
  information. The whole script must reach about {target} spoken words, by staying longer in
  the moments that matter.
Return only the script, starting with the # title line."""
    text = await ctx.llm.generate_text(
        node="script_writer",
        system=system_for(ROLE, DETAIL),
        user=user,
        temperature=0.8,
        max_tokens=8000,
    )
    deeper = _tidy(text, title)
    # A shorter (often truncated) or thinner answer never replaces a complete draft.
    thinner = narrator_share(deeper) < min(share, MIN_SHARE)
    if thinner or word_count(deeper) <= words:
        logger.warning("deepening pass not usable; keeping the draft")
        return script
    return deeper
