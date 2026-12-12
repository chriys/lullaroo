"""Style & Voice Adapter — converts a performance script into TTS direction."""

from __future__ import annotations

from agents.base import AgentContext, series_block, system_for
from agents.demo import demo_tts_script
from agents.tts_utils import normalize_tts_script
from core.voices import (
    default_narrator_voice,
    narration_style,
    normalize_provider,
    provider_label,
    provider_voices,
    resolve_cast,
    voice_meta,
)
from memory.models import CharacterBible, EpisodeBrief, SeriesBible, TTSScript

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
        title = next(
            (
                line[2:].strip()
                for line in script.splitlines()
                if line.startswith("# ")
            ),
            "Episode",
        )
        return demo_tts_script(
            script,
            title,
            characters,
            provider=provider_id,
            voice_map=cast,
            narrator_voice=narrator,
            single_narrator=single_narrator,
        )

    legal = ", ".join(voice.id for voice in provider_voices(provider_id))
    if single_narrator:
        cast_block = (
            f"- NARRATOR: {narrator} (performs every role in the episode)"
        )
        style = narration_style(brief.narration_style)
        mode_block = (
            "SINGLE NARRATOR MODE\n"
            "One narrator performs every role. Every segment uses the "
            f"narrator voice id {narrator}.\n"
            f"{style.direction}\n"
            "Keep the character name as the speaker label. Separate people through direction "
            "only: add a register cue — \"lower masculine register\", \"lighter feminine "
            "register\", \"neutral register\" — plus the emotion, so pitch, pace and presence "
            "shift between characters.\n"
        )
        voice_rule = (
            "- Every segment uses the narrator voice id. Keep the speaker label; the "
            "direction carries the character shift."
        )
    else:
        voices = "\n".join(
            _voice_line(
                provider_id,
                cast.get(character.name.upper())
                or cast.get(character.id)
                or default_narrator_voice(provider_id),
                character.speech_patterns or character.role,
            )
            for character in characters.characters
        )
        cast_block = f"{voices}\n- NARRATOR: {narrator} (always)"
        mode_block = ""
        voice_rule = (
            "- Use the exact voice id mapped to each speaker. Never invent, swap or reuse a "
            f"voice. Legal ids: {legal}. The narrator never voices a character and vice versa."
        )

    user = f"""SERIES BIBLE (tone)
{series_block(series)}

NARRATION PROVIDER
{provider_label(provider_id)} · every voice id below is legal only for this provider.

CAST AND VOICE MAP
{cast_block}

{mode_block}PERFORMANCE VOCABULARY
{PERFORMANCE_VOCABULARY}

EPISODE BRIEF
{brief.model_dump_json(indent=2)}

{delivery_notes and "DELIVERY NOTES FROM THE DIRECTOR" + chr(10) + delivery_notes or ""}

SCRIPT
{script}

TASK
Convert the script into a TTS performance script.
- Every spoken line in the script must appear in exactly one segment. Do not rewrite dialogue.
{voice_rule}
- Merge consecutive lines from the same speaker into one segment.
- Split long speeches at sentence boundaries into 1–3 sentence segments.
- Scene headings and parentheticals are NEVER spoken. Never include `(SFX: ...)`
  lines in segments; a separate sound-design pass renders them.
- Every segment needs a short emotional direction (max 10 words) chosen from the
  performance vocabulary, e.g. "whispered, afraid, close" or "cold, clipped fury".
  The direction drives real acting: whispers, breath, pitch and pace. Vary it line to line;
  never repeat one flat note for a whole scene.
- 25–45 segments for a 15-minute episode; scale proportionally for other lengths.
- pause_after_ms: 200–500 between dialogue lines; 900–1400 at scene changes; never > 1800.
- speaker is the character name in capitals, or NARRATOR.
- Title is the episode title.
- Preserve the cliffhanger as the final spoken segment.
Return the complete TTS script."""
    result = await ctx.llm.generate_json(
        node="style_voice_adapter",
        system=system_for(ROLE, SINGLE_DETAIL if single_narrator else DETAIL),
        user=user,
        schema=TTSScript,
        temperature=0.3,
        max_tokens=8000,
    )
    if not result.title:
        result.title = "Episode"
    return normalize_tts_script(
        result,
        characters,
        provider=provider_id,
        voice_map=cast,
        single_narrator=single_narrator,
    )
