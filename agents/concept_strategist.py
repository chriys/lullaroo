"""Concept Strategist — turns a genre engine into greenlight-ready series ideas."""

from __future__ import annotations

import hashlib

from agents.base import AgentContext, dump, system_for
from core.utils import now_iso, slugify
from memory.models import (
    VOICE_ARCHETYPES,
    Character,
    CharacterBible,
    ConceptCandidates,
    ConceptLead,
    ConceptScores,
    SeriesBible,
    SeriesConcept,
)

ROLE = "Concept Strategist"
DETAIL = """You design serialised audio drama for a daily production line. You think in
repeatable engines, not vibes: a promise the listener can repeat, two leads with
incompatible wants, a season question, an episode loop, a cliffhanger grammar and a
production signature that can survive ten episodes.

Your audience is Gen Z adults (18+), but never write down to them or reduce them to
memes. Tap universal tensions: intimacy, identity, money, friendship, surveillance,
justice, family, desire and the fear of being perceived. Keep leads 18 or older.
Never copy a living creator's work, voice or characters. Be specific about place,
work and texture. A trend is a hypothesis; execution is the product."""


async def run(
    ctx: AgentContext,
    *,
    engines: list[dict],
    audience: str,
    platform: str,
    target_length_minutes: int,
    season_length: int,
    heat: int,
    tension: int,
    humor: int,
    notes: str,
    count: int = 3,
) -> list[SeriesConcept]:
    if ctx.demo:
        return demo_concepts(
            engines=engines,
            audience=audience,
            platform=platform,
            target_length_minutes=target_length_minutes,
            season_length=season_length,
            heat=heat,
            tension=tension,
            humor=humor,
            notes=notes,
            count=count,
        )

    user = f"""CHOSEN GENRE ENGINE(S)
{dump(engines, limit=12000)}

BRIEF CONSTRAINTS
audience: {audience}
platform: {platform}
target episode length: {target_length_minutes} minutes
season length: {season_length} episodes
heat: {heat}/5 · tension: {tension}/5 · humour: {humor}/5
director notes: {notes or "None."}

TASK
Create {count} distinct, greenlight-ready series concepts for a daily audio drama.
Each concept must:
- have a title a listener can search for; no colon-stuffed franchise names;
- make a promise in one sentence, then a premise that complicates it;
- build the romance/relationship and the external engine so they feed each other;
- use two adult leads (18+) with incompatible wants and real chemistry;
- define a season question, a repeatable episode loop and a 6–8 beat season arc;
- include 3–6 testable world rules, 3–5 motifs, 4–8 tropes and a visual/voice signature;
- feel contemporary through specificity, not slang or stereotypes;
- avoid IP, real public figures, and any sexual content involving minors.

Score each concept honestly. Make the three concepts genuinely different angles, not
three titles for the same show. Return the required JSON object only."""
    result = await ctx.llm.generate_json(
        node="concept_strategist",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=ConceptCandidates,
        temperature=0.85,
        max_tokens=6500,
    )
    concepts = result.concepts[:count]
    if not concepts:
        raise ValueError("The concept strategist returned no concepts")
    return concepts


# --------------------------------------------------------------------- demo
_TITLES = [
    "The Last Good Night",
    "What We Owe the Dark",
    "A Small Unforgivable Thing",
    "The Quiet Part",
    "After the Signal",
    "The House That Kept Us",
    "Something We Can Survive",
    "The Shape of a Secret",
]

_FIRST_NAMES = [
    "Noa",
    "Iris",
    "Wren",
    "Cassian",
    "Sable",
    "Milo",
    "Tessa",
    "Rowan",
    "Ade",
    "Lena",
]

_LAST_NAMES = ["Vale", "Bell", "Okafor", "Reed", "Quinn", "Hart", "Mercer", "Sato", "Cross"]

_ARCHETYPES = [
    (
        "The one who came back",
        "To prove the official story is a lie — and to stop being the person who left.",
        "They were there the night it happened and have never told the whole truth.",
    ),
    (
        "The one who stayed",
        "To keep the place they built from being taken apart by outsiders.",
        "They have already made a deal with the person the lead is hunting.",
    ),
    (
        "The outsider with a key",
        "To belong without becoming the thing this world rewards.",
        "Their access is not an accident; someone chose them for it.",
    ),
    (
        "The charming obstacle",
        "To keep everyone close enough to control and far enough to survive.",
        "They are the only person who knows what the season question will cost.",
    ),
]

_SETTINGS = [
    "a flooded island",
    "a members-only arts school",
    "a failing regional radio station",
    "a night-shift delivery depot",
    "a coastal town after the last ferry",
    "a court that meets after midnight",
    "a creator house with one dead phone",
    "a city that never quite sleeps",
]

_BEATS = [
    "The lead accepts a job, invitation or bargain that should have been refused.",
    "Forced proximity turns the central lie into a daily negotiation.",
    "A physical clue contradicts the story everyone agreed to tell.",
    "An outsider makes a claim that splits the leads' fragile alliance.",
    "The secret surfaces in a place where neither can walk away.",
    "A betrayal re-reads an earlier act of care as a calculated move.",
    "The season question is answered — at a price the lead cannot un-pay.",
]


def _score(heat: int, tension: int, humor: int, index: int, engine: dict) -> ConceptScores:
    boost = (index % 3) * 0.4
    hook = min(9.8, 8.2 + boost + tension * 0.15)
    trope = min(9.8, 8.0 + boost + len(engine.get("tropes", [])) * 0.12)
    pull = min(9.8, 8.1 + boost + heat * 0.12)
    serial = min(9.8, 8.0 + boost + tension * 0.13)
    audience = min(9.8, 8.4 + boost + (1 if "Gen Z" in engine.get("audience", "") else 0))
    freshness = min(9.8, 7.9 + boost + humor * 0.1)
    overall = round(
        (hook + trope + pull + serial + audience + freshness) / 6
        - (index * 0.18),
        1,
    )
    return ConceptScores(
        hook=round(hook, 1),
        trope_clarity=round(trope, 1),
        emotional_pull=round(pull, 1),
        serial_engine=round(serial, 1),
        audience_fit=round(audience, 1),
        freshness=round(freshness, 1),
        overall=max(0.0, overall),
    )


def demo_concepts(
    *,
    engines: list[dict],
    audience: str,
    platform: str,
    target_length_minutes: int,
    season_length: int,
    heat: int,
    tension: int,
    humor: int,
    notes: str,
    count: int = 3,
) -> list[SeriesConcept]:
    if not engines:
        engines = [
            {
                "id": "romance-mystery",
                "name": "Romance + Mystery",
                "promise": "They fall in love, but one of them is hiding something.",
                "genre": "Romantic mystery",
                "tagline": "Every kiss is a clue.",
                "tone": "Warm noir",
                "tropes": ["forced proximity", "secret identity"],
                "season_question": "Which version of the person you love is real?",
                "episode_loop": "One intimacy milestone reveals one lie.",
                "cliffhanger_style": "A discovered object re-reads the last scene.",
                "visual_signature": "Rain, warm lamps, 35mm grain.",
                "voice_signature": "Close whispers and held breaths.",
                "content_notes": "PG-13 · adult romance, betrayal.",
                "why_now": "Intimacy as investigation.",
                "lead_energy": "An observant outsider and a charming liar.",
            }
        ]
    selected = [engines[index % len(engines)] for index in range(count)]
    concepts: list[SeriesConcept] = []
    for index, engine in enumerate(selected):
        setting = _SETTINGS[(index + len(notes)) % len(_SETTINGS)]
        title = _TITLES[(index + len(engine["id"])) % len(_TITLES)]
        first = _FIRST_NAMES[index % len(_FIRST_NAMES)]
        second = _FIRST_NAMES[(index + 3) % len(_FIRST_NAMES)]
        last_one = _LAST_NAMES[(index + 1) % len(_LAST_NAMES)]
        last_two = _LAST_NAMES[(index + 5) % len(_LAST_NAMES)]
        lead_one, lead_two = _ARCHETYPES[index % len(_ARCHETYPES)], _ARCHETYPES[
            (index + 2) % len(_ARCHETYPES)
        ]
        tropes = list(dict.fromkeys([*engine.get("tropes", []), "slow burn", "found family"]))[:7]
        premise = (
            f"In {setting}, {first} {last_one} and {second} {last_two} are forced into an "
            f"uneasy alliance by the same buried secret. {engine['promise']} "
            f"Every answer makes the season question more dangerous: {engine['season_question']}"
        )
        concepts.append(
            SeriesConcept(
                engine_id=str(engine["id"]),
                title=title,
                logline=engine["promise"],
                promise=engine["promise"],
                premise=premise,
                genre=str(engine.get("genre") or engine["name"]),
                tone=str(engine.get("tone") or "Warm, tense, contemporary"),
                audience=audience,
                platform=platform,
                format=f"{platform} · {target_length_minutes} min",
                rating="PG-13",
                heat=heat,
                tension=tension,
                humor=humor,
                target_length_minutes=target_length_minutes,
                season_length=season_length,
                season_question=str(engine.get("season_question") or "What will they risk to know the truth?"),
                episode_loop=str(engine.get("episode_loop") or "One answer creates one new impossible question."),
                cliffhanger_style=str(engine.get("cliffhanger_style") or "A reveal that re-reads an earlier act of care."),
                tropes=tropes,
                season_arc=_BEATS[: min(7, max(4, season_length))],
                world_rules=[
                    "The world of this story runs on one public rule: "
                    f"{str(engine.get('tagline', 'everyone knows the cost of asking')).rstrip('.')}.",
                    "No one can leave the central situation without paying a visible price.",
                    "Every episode must answer one question and make a larger one unavoidable.",
                    "The leads can lie to each other, but the audience must always be able to hear the cost.",
                ],
                motifs=["a recurring sound that means danger", "an object that changes hands", "the last light before a decision"],
                leads=[
                    ConceptLead(
                        name=f"{first} {last_one}",
                        role="lead",
                        age="23",
                        archetype=lead_one[0],
                        want=lead_one[1],
                        secret=lead_one[2],
                        chemistry=f"Wants the same future as {second}, but cannot survive being known by them.",
                    ),
                    ConceptLead(
                        name=f"{second} {last_two}",
                        role="co-lead / love interest",
                        age="25",
                        archetype=lead_two[0],
                        want=lead_two[1],
                        secret=lead_two[2],
                        chemistry=f"Can read {first} faster than anyone — and is terrified of being read back.",
                    ),
                ],
                visual_signature=str(engine.get("visual_signature") or "Warm noir, 35mm grain, faces half-lit."),
                voice_signature=str(engine.get("voice_signature") or "Close-mic intimacy, silence as a threat."),
                why_now=str(engine.get("why_now") or "A familiar promise, made specific."),
                content_notes=str(engine.get("content_notes") or "PG-13 · adult themes."),
                scores=_score(heat, tension, humor, index, engine),
            )
        )
    return concepts


# ----------------------------------------------------------------- scaffold
def concept_to_bible(concept: SeriesConcept) -> SeriesBible:
    return SeriesBible(
        title=concept.title,
        language=concept.language,
        logline=concept.logline,
        premise=concept.premise,
        genre=concept.genre,
        tone=concept.tone,
        rating=concept.rating,
        engine_id=concept.engine_id,
        audience=concept.audience,
        platform=concept.platform,
        format=concept.format,
        season_question=concept.season_question,
        episode_loop=concept.episode_loop,
        tropes=concept.tropes,
        visual_signature=concept.visual_signature,
        voice_signature=concept.voice_signature,
        content_notes=concept.content_notes,
        target_length_minutes=concept.target_length_minutes,
        season_length=concept.season_length,
        heat=concept.heat,
        tension=concept.tension,
        humor=concept.humor,
        world_rules=concept.world_rules,
        season_arc=concept.season_arc,
        source_story=concept.source_story,
        motifs=concept.motifs,
        continuity_ledger=[],
        updated_at=now_iso(),
    )


CHARACTER_VOICE_ARCHETYPES = tuple(
    archetype for archetype in VOICE_ARCHETYPES if archetype != "neutral"
)


def _voice_for(name: str) -> str:
    index = int(hashlib.sha1(name.encode("utf-8")).hexdigest()[:6], 16)
    return CHARACTER_VOICE_ARCHETYPES[index % len(CHARACTER_VOICE_ARCHETYPES)]


def concept_to_characters(concept: SeriesConcept) -> CharacterBible:
    characters: list[Character] = []
    used: set[str] = set()
    own_story = bool(concept.source_story)
    for lead in concept.leads:
        base_id = slugify(lead.name, fallback="lead")
        character_id = base_id
        suffix = 2
        while character_id in used:
            character_id = f"{base_id}-{suffix}"
            suffix += 1
        used.add(character_id)
        others = [item for item in concept.leads if item.name != lead.name]
        relationships = {
            slugify(other.name, fallback="lead"): other.chemistry
            for other in others
            if other.chemistry
        }
        invented_speech = (
            f"Speaks like {lead.archetype.lower()}; wants {lead.want.lower()} "
            "and protects the want with a different answer every time."
        )
        characters.append(
            Character(
                id=character_id,
                name=lead.name,
                role=lead.role,
                age=lead.age,
                archetype=lead.archetype,
                voice=_voice_for(lead.name),
                speech_patterns=lead.speech if own_story else invented_speech,
                desire=lead.want,
                # Nothing is invented about the people of the director's own story.
                fear=""
                if own_story
                else "Being truly known by the one person who can see the whole pattern.",
                secret=lead.secret,
                relationships=relationships,
                arc_state=""
                if own_story
                else "At the opening of the season: still certain they are the reasonable one.",
                visual_prompt=(
                    f"{concept.visual_signature} — {lead.name}, {lead.archetype}, "
                    "cinematic 35mm, production still, no text"
                ),
            )
        )
    return CharacterBible(
        characters=characters,
        dynamics=[
            *[lead.chemistry for lead in concept.leads[:2] if lead.chemistry],
            f"The season question binds them: {concept.season_question}",
        ],
        updated_at=now_iso(),
    )
