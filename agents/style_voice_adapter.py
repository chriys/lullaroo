"""Style & Voice Adapter — converts a performance script into TTS direction."""

from __future__ import annotations

from agents.base import AgentContext, series_block, system_for
from agents.demo import demo_tts_script
from agents.tts_utils import (
    ScriptLine,
    announce_speakers,
    normalize_tts_script,
    parse_script_lines,
    segments_from_lines,
)
from core.llm import LLMError
from core.logging import get_logger
from core.voices import (
    default_narrator_voice,
    narration_style,
    normalize_provider,
    resolve_cast,
    voice_meta,
)
from memory.models import (
    CharacterBible,
    EpisodeBrief,
    LineDirections,
    SeriesBible,
    TTSScript,
)

logger = get_logger("lullaroo.voice_adapter")


def title_of(script: str) -> str:
    return next(
        (line[2:].strip() for line in script.splitlines() if line.startswith("# ")),
        "Episode",
    )

ROLE = "Style & Voice Adapter"
DETAIL = """You are the audio director preparing a script for a cinematic text-to-speech
performance. You preserve every spoken line and the writer's rhythm. You split at breath
points, merge lines that one voice should carry, keep performance notes out of the spoken
text, and make the cast distinguishable by voice alone.

You direct actors, not narrators. Every segment carries an emotional direction — whispered
grief, controlled fury, tender disbelief — so the renderer can perform the line rather than
read it. You never describe accents, stereotypes or impressions."""

SINGLE_DETAIL = """You are the audio director preparing a script for one narrator, in the
narration style the brief asks for. A single voice performs every role. You preserve every spoken line and
the writer's rhythm, split at breath points and merge lines one voice should carry. You separate
people with direction, never casting: the narrator shifts pitch, pace and register by character
and emotion. You never describe accents, stereotypes or impressions, and you never assign a
second voice."""

PERFORMANCE_VOCABULARY = (
    "tender, wistful, amused, urgent, fearful, sorrowful, furious, whispered, commanding, neutral"
)


def _voice_line(provider: str, voice_id: str, speech: str) -> str:
    meta = voice_meta(provider, voice_id)
    label = f"{meta.name} ({meta.descriptor})" if meta else voice_id
    return f"- {voice_id} — {label}. {speech}".strip()


async def run(
    ctx: AgentContext,
    *,
    brief: EpisodeBrief,
    series: SeriesBible,
    characters: CharacterBible,
    script: str,
    delivery_notes: str = "",
    provider: str | None = None,
    voice_map: dict[str, str] | None = None,
    narrator_voice: str | None = None,
    single_narrator: bool = False,
) -> TTSScript:
    provider_id = normalize_provider(
        provider or brief.tts_provider or ctx.settings.resolved_tts_provider,
        ctx.settings.resolved_tts_provider,
    )
    single_narrator = bool(single_narrator or brief.single_narrator)
    cast = resolve_cast(
        provider_id,
        list(characters.characters),
        voice_map or brief.voice_cast,
        single_narrator=single_narrator,
    )
    narrator = narrator_voice or cast.get("NARRATOR") or default_narrator_voice(provider_id)
    cast["NARRATOR"] = narrator

    if ctx.demo:
        return demo_tts_script(
            script,
            title_of(script),
            characters,
            provider=provider_id,
            voice_map=cast,
            narrator_voice=narrator,
            single_narrator=single_narrator,
            announce=brief.announce_speakers,
        )

    lines = parse_script_lines(script)
    if not lines:
        lines = [ScriptLine(speaker="NARRATOR", text=title_of(script))]
    numbered = "\n".join(
        f"{number}. {line.speaker}: {line.text}"
        + (f"  ({line.hint})" if line.hint else "")
        + ("  [new scene before this line]" if line.scene_break else "")
        for number, line in enumerate(lines, start=1)
    )
    if single_narrator:
        style = narration_style(brief.narration_style)
        mode_block = (
            "ONE NARRATOR performs every role. "
            f"{style.direction}\n"
            "Keep the delivery natural and steady from line to line: shift register only "
            "lightly between characters (\"slightly lower register\", \"slightly lighter "
            "register\") and keep the same pace — no sudden whispers, shouts or tempo jumps "
            "unless the line truly demands it.\n"
        )
    else:
        mode_block = "Each character has their own voice; the narrator stays steady.\n"

    user = f"""SERIES BIBLE (tone)
{series_block(series, with_story=False)}

{mode_block}PERFORMANCE VOCABULARY
{PERFORMANCE_VOCABULARY}

{delivery_notes and "DELIVERY NOTES FROM THE DIRECTOR" + chr(10) + delivery_notes or ""}

NUMBERED SCRIPT (the exact words that will be spoken — you do not change them)
{numbered}

TASK
Direct the delivery of every numbered line. Return {{"lines": [...]}} with one entry
per line number:
- n: the line number.
- direction: a short acting note (max 10 words) from the performance vocabulary, e.g.
  "warm, steady" or "quiet, uneasy". Respect the writer's note in parentheses.
  Favour a constant, natural tone; reserve strong colours for the strongest moments.
- pause_after_ms: 250–450 between lines of a conversation, 600–900 after a narration
  beat, 900–1400 before a new scene; never above 1800.
Do not rewrite, add, merge or drop lines: the text is fixed."""
    directions: dict[int, tuple[str, int | None]] = {}
    try:
        result = await ctx.llm.generate_json(
            node="style_voice_adapter",
            system=system_for(ROLE, SINGLE_DETAIL if single_narrator else DETAIL),
            user=user,
            schema=LineDirections,
            temperature=0.3,
            max_tokens=8000,
        )
        directions = {
            item.n: (item.direction.strip(), item.pause_after_ms) for item in result.lines
        }
    except LLMError as exc:
        # Directions are polish; the words still go out exactly as written.
        logger.warning("voice direction failed, using the writer's notes: %s", exc)
    segments = segments_from_lines(lines, directions)
    if brief.announce_speakers:
        segments = announce_speakers(segments, characters)
    return normalize_tts_script(
        TTSScript(title=title_of(script), segments=segments),
        characters,
        provider=provider_id,
        voice_map=cast,
        single_narrator=single_narrator,
    )
