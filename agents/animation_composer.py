"""Animation Composer — plans the cinematic stills for the Ken Burns sequence."""

from __future__ import annotations

from agents.base import AgentContext, characters_block, series_block, system_for
from agents.demo import demo_scene_plan
from memory.models import CharacterBible, EpisodeBrief, Outline, ScenePlan, SeriesBible

ROLE = "Animation / Video Composer"
DETAIL = """You are the visual director for an audio-first production. The images do not
explain the story; they hold the emotional temperature of the scene and give the ear
something to lean against. You plan a small set of iconic, filmable stills with consistent
character looks and a restrained palette. You never put words in an image."""


async def run(
    ctx: AgentContext,
    *,
    brief: EpisodeBrief,
    series: SeriesBible,
    characters: CharacterBible,
    outline: Outline,
    script: str,
    max_scenes: int,
    feedback: str = "",
) -> ScenePlan:
    if ctx.demo:
        return demo_scene_plan(
            outline=outline,
            series=series,
            characters=characters,
            max_scenes=max_scenes,
        )

    user = f"""SERIES BIBLE
{series_block(series, with_story=False)}

CHARACTER LOOKS
{characters_block(characters)}

EPISODE BRIEF
{brief.model_dump_json(indent=2)}

APPROVED OUTLINE
{outline.model_dump_json(indent=2)}

FINAL SCRIPT
{script}

{feedback and "VISUAL NOTES FROM THE HUMAN DIRECTOR" + chr(10) + feedback or ""}

TASK
Plan 4–{max_scenes} cinematic stills that trace the episode's emotional arc in order.
- One still per major turn. The set must read as a sequence, not a mood board.
- Reuse the characters' visual_prompt looks so the cast is recognisable between frames.
- Each prompt must be self-contained: shot size, subject, wardrobe, environment, light
  source, palette, lens/film feel, and mood. Keep it under 90 words.
- Composition must leave room for a title card elsewhere; no words, letters, signs,
  captions, logos or watermarks anywhere in the image.
- PG-13: no explicit sexual content, no gore, no real public figures, no children in peril.
- Suggested palette: {series.tone or "moody cinematic"}.
- Choose motion per scene: zoom_in for intimacy, zoom_out for isolation, pan_left/right
  for geography or pursuit.
- source_beat should name the outline beat the still belongs to.
Return the complete scene plan."""
    plan = await ctx.llm.generate_json(
        node="animation_composer",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=ScenePlan,
        temperature=0.7,
        max_tokens=3500,
    )
    scenes = plan.scenes[:max_scenes]
    for index, scene in enumerate(scenes):
        scene.id = index + 1
        if "no text" not in scene.prompt.lower():
            scene.prompt = (
                scene.prompt.rstrip(". ") + ". No text, no watermark, no logos."
            )
    return ScenePlan(scenes=scenes)
