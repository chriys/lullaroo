"""Style & Voice Adapter — converts a performance script into TTS direction."""

from __future__ import annotations

from agents.base import AgentContext, series_block, system_for
from agents.demo import demo_tts_script
from agents.tts_utils import normalize_tts_script
from memory.models import CharacterBible, EpisodeBrief, SeriesBible, TTSScript

ROLE = "Style & Voice Adapter"
DETAIL = """You are the audio director preparing a script for text-to-speech. You preserve
every spoken line and the writer's rhythm. You split at breath points, merge lines that one
voice should carry, keep performance notes out of the spoken text, and make the cast
distinguishable by voice alone."""


async def run(
    ctx: AgentContext,
    *,
    brief: EpisodeBrief,
    series: SeriesBible,
    characters: CharacterBible,
    script: str,
    delivery_notes: str = "",
) -> TTSScript:
    if ctx.demo:
        title = next(
            (
                line[2:].strip()
                for line in script.splitlines()
                if line.startswith("# ")
            ),
            "Episode",
        )
        return demo_tts_script(script, title, characters)

    voices = "\n".join(
        f"- {character.name}: {character.voice} — {character.speech_patterns or character.role}"
        for character in characters.characters
    )
    user = f"""SERIES BIBLE (tone)
{series_block(series)}

CAST AND VOICE MAP
{voices}
- NARRATOR: onyx (always)

EPISODE BRIEF
{brief.model_dump_json(indent=2)}

{delivery_notes and "DELIVERY NOTES FROM THE DIRECTOR" + chr(10) + delivery_notes or ""}

SCRIPT
{script}

TASK
Convert the script into a TTS performance script.
- Every spoken line in the script must appear in exactly one segment. Do not rewrite dialogue.
- Only these voices are legal: alloy, echo, fable, nova, shimmer for characters; onyx for
  the narrator. Never assign onyx to a character.
- Merge consecutive lines from the same speaker into one segment.
- Split long speeches at sentence boundaries into 1–3 sentence segments.
- Scene headings and parentheticals are NEVER spoken. Put a short direction on the first
  segment of the scene (max 12 words), e.g. "cold open, close and low".
- 25–45 segments for a 15-minute episode; scale proportionally for other lengths.
- pause_after_ms: 200–500 between dialogue lines; 900–1400 at scene changes; never > 1800.
- speaker is the character name in capitals, or NARRATOR.
- Title is the episode title.
- Preserve the cliffhanger as the final spoken segment.
Return the complete TTS script."""
    result = await ctx.llm.generate_json(
        node="style_voice_adapter",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=TTSScript,
        temperature=0.3,
        max_tokens=8000,
    )
    if not result.title:
        result.title = "Episode"
    return normalize_tts_script(result, characters)
