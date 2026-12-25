"""Character Chronicler — records how the cast moved once a script is approved."""

from __future__ import annotations

from agents.base import AgentContext, characters_block, series_block, system_for
from memory.models import (
    CHARACTER_HISTORY_LIMIT,
    CharacterBible,
    CharacterChange,
    CharacterEvolution,
    SeriesBible,
)

ROLE = "Character Chronicler"
DETAIL = """You keep the record of how every character changes across a serialized drama.
After an episode is approved you note, for each character who appears, what genuinely shifted:
their position in the story, a relationship, a secret that came out. You record only what
happened on air in this script — never plans, never what might happen next."""


def episode_label(episode_number: int | None) -> str:
    return f"Ep {episode_number}" if episode_number else "Episode"


def _appears(script: str, name: str) -> bool:
    upper = script.upper()
    return any(part and part in upper for part in (name.upper(), name.split()[0].upper()))


def demo_evolution(characters: CharacterBible, script: str) -> CharacterEvolution:
    """Deterministic record for demo mode: who appeared, arc unchanged."""
    return CharacterEvolution(
        changes=[
            CharacterChange(
                character_id=character.id,
                summary=f"{character.name} is on air this episode.",
                arc_state=character.arc_state,
            )
            for character in characters.characters
            if _appears(script, character.name)
        ]
    )


async def run(
    ctx: AgentContext,
    *,
    series: SeriesBible,
    characters: CharacterBible,
    script: str,
    episode_number: int | None,
) -> CharacterEvolution:
    if ctx.demo or not characters.characters:
        return demo_evolution(characters, script)

    user = f"""SERIES BIBLE
{series_block(series, with_story=False)}

CHARACTER BIBLE GOING INTO THIS EPISODE
{characters_block(characters)}

APPROVED SCRIPT — {episode_label(episode_number)}
{script}

TASK
Return {{"changes": [...]}} with one entry per character who appears or is materially
affected in this script. Skip characters this episode does not touch.
- character_id: an exact id from the character bible.
- summary: one sentence on what changed for them in this episode, in past tense.
- arc_state: where they stand at the END of this episode.
- relationships: only the dynamics that changed, keyed by the other character's id.
- revealed: secrets or facts about them that came out on air (empty if none).
Record only what happens in the script."""
    evolution = await ctx.llm.generate_json(
        node="character_chronicler",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=CharacterEvolution,
        temperature=0.3,
        max_tokens=3000,
    )
    known = {character.id for character in characters.characters}
    evolution.changes = [change for change in evolution.changes if change.character_id in known]
    return evolution


def apply_evolution(
    characters: CharacterBible,
    evolution: CharacterEvolution,
    episode_number: int | None,
) -> CharacterBible:
    """Fold one episode's changes into the bible and its per-character history."""
    updated = characters.model_copy(deep=True)
    by_id = updated.character_map()
    label = episode_label(episode_number)
    for change in evolution.changes:
        character = by_id.get(change.character_id)
        if character is None:
            continue
        if change.arc_state.strip():
            character.arc_state = change.arc_state.strip()
        for other, dynamic in change.relationships.items():
            if other in by_id and other != character.id and dynamic.strip():
                character.relationships[other] = dynamic.strip()
        entry = f"{label}: {change.summary.strip()}"
        if change.revealed:
            revealed = [item.strip().rstrip(".") for item in change.revealed if item.strip()]
            if revealed:
                entry += " Revealed: " + "; ".join(revealed) + "."
        character.history = (character.history + [entry])[-CHARACTER_HISTORY_LIMIT:]
    return updated
