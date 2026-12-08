"""Deterministic demo engine.

Used when no LLM key is configured (``DEMO_MODE=auto``) and by the test suite.
It produces structure-valid, genre-shaped content so the whole pipeline — gates,
TTS, images, video, packaging — can be exercised without spending tokens.
"""

from __future__ import annotations

import hashlib

from agents.tts_utils import (
    NARRATOR_NAMES,
    SPEAKER_RE,
    clean_spoken_text,
    normalize_tts_script,
    split_sentences,
)
from core.utils import word_count
from core.voices import (
    archetype_for,
    default_narrator_voice,
    resolve_cast,
    resolve_character_voice,
)
from memory.models import (
    VOICE_ARCHETYPES,
    Character,
    CharacterBible,
    ContinuityReport,
    CriticReport,
    EpisodeBrief,
    Outline,
    OutlineBeat,
    OutlineCandidates,
    OutlineReview,
    OutlineScore,
    ScenePlan,
    SceneVisual,
    SeriesBible,
    TTSScript,
    TTSSegment,
)

TITLE_POOL = [
    "What the Tide Returns",
    "The Second Dive",
    "Low Water",
    "A Bell in the Dark",
    "The Locked Room",
    "Undertow",
    "What the Water Kept",
    "High Water",
]

LOCATIONS = [
    "EXT. THE CAUSEWAY — NIGHT",
    "INT. THE SALT HOUSE — NIGHT",
    "INT. THE BOATHOUSE — PRE-DAWN",
    "EXT. THE CLIFF PATH — DUSK",
    "INT. THE SALT HOUSE — NIGHT",
    "EXT. THE CAUSEWAY — NIGHT",
]

SFX = [
    "Rain needles the water. A winch cable groans.",
    "Wind worries at a loose shutter. A clock stops.",
    "Water laps against a hull. Something knocks below the floorboards.",
    "Gulls. Far off, a bell rings once underwater.",
    "A door closes downstairs. Neither of them moves.",
    "The tide is already over the causeway.",
]

DIALOGUE_POOL = [
    [
        ("A", "You're early."),
        ("B", "You're wrong."),
        ("A", "Then tell me I'm wrong."),
        ("B", "You already know you're not."),
    ],
    [
        ("A", "We shouldn't be in the same room."),
        ("B", "Then stop finding reasons to put us in one."),
        ("A", "I'm here for the job."),
        ("B", "That would be easier to believe if you'd brought a torch."),
    ],
    [
        ("A", "Why did you bring me here?"),
        ("B", "Because you're the only person who tells me the truth."),
        ("A", "You hate the truth."),
        ("B", "I hate that I need it from you."),
    ],
    [
        ("A", "The box has your name on it."),
        ("B", "That isn't possible."),
        ("A", "It's in your hand."),
        ("B", "Then someone wants me to believe it."),
    ],
    [
        ("A", "How long have you known?"),
        ("B", "Long enough to be ashamed of it."),
        ("A", "That isn't an answer."),
        ("B", "It's the only one I can give you tonight."),
    ],
    [
        ("A", "Say the rest of it."),
        ("B", "You won't like me when I do."),
        ("A", "I don't like you now."),
        ("B", "Then at least you'll be consistent."),
    ],
]

DIRECTIONS = [
    "(a beat too long)",
    "(not quite asking)",
    "(carefully)",
    "(almost a laugh)",
    "(moving closer despite herself)",
]

# Demo mode should still feel like the series it is producing, not like an
# unrelated sample episode. Each pack gives the deterministic writer its own
# locations, sounds and discovery engine.
WORLD_PACKS: dict[str, dict[str, object]] = {
    "gothic": {
        "titles": TITLE_POOL,
        "locations": LOCATIONS,
        "sfx": SFX,
        "object": "a locked brass box",
        "object_action": "pulls a locked brass box from the water in front of a crowd",
        "anchor": "the causeway",
        "blocker": "The causeway floods",
        "discovery_title": "What the water kept",
        "discovery": "A second discovery contradicts the official story",
    },
    "digital": {
        "titles": ["The Dead Group Chat", "Read Receipts", "What the Feed Kept", "Off the Record", "Seen 2:13 AM", "The Last Story"],
        "locations": [
            "INT. THE CREATOR HOUSE — NIGHT",
            "INT. THE MAIN BEDROOM — 2:13 AM",
            "EXT. THE PARKING GARAGE — NIGHT",
            "INT. THE EDIT SUITE — PRE-DAWN",
            "EXT. THE ROOFTOP — DUSK",
            "INT. THE CREATOR HOUSE — NIGHT",
        ],
        "sfx": [
            "A phone vibrates against glass. Then again. Then stops.",
            "A ring light hums over a room full of empty cups.",
            "A voice note starts, stops, and starts again.",
            "Notifications stack up in a dark room. No one reaches for the phone.",
            "A door closes downstairs. The live stream is still running.",
            "The group chat goes quiet at the worst possible moment.",
        ],
        "object": "a dead phone",
        "object_action": "lifts a dead phone out of a planter in front of a crowd",
        "anchor": "the creator house",
        "blocker": "The security shutters drop",
        "discovery_title": "What the feed kept",
        "discovery": "A deleted post contradicts the story everyone agreed to tell",
    },
    "academy": {
        "titles": ["The Honour Roll", "A Small Unforgivable Thing", "The Quiet Room", "The Last Seminar", "Terms of Admission", "What the Library Kept"],
        "locations": [
            "INT. THE LIBRARY — NIGHT",
            "INT. THE DORMITORY — PRE-DAWN",
            "EXT. THE QUAD — DUSK",
            "INT. THE SEMINAR ROOM — NIGHT",
            "INT. THE ARCHIVE — NIGHT",
            "EXT. THE BELL TOWER — NIGHT",
        ],
        "sfx": [
            "A clock strikes in an empty hall. Someone stops walking.",
            "A pen scratches across paper in a room that should be empty.",
            "Rain crowds the library windows. A chair scrapes back.",
            "A key turns in a door that is supposed to be locked.",
            "Footsteps follow the same rhythm on the floor above.",
            "The bell tower rings once, hours early.",
        ],
        "object": "a sealed examination envelope",
        "object_action": "finds a sealed examination envelope where it should not be",
        "anchor": "the archive",
        "blocker": "The campus locks down",
        "discovery_title": "What the archive kept",
        "discovery": "A name in the archive contradicts the official story",
    },
    "crime": {
        "titles": ["Low Water", "The Second Key", "A Clean Exit", "The Last Job", "What the City Kept", "No Safe House"],
        "locations": [
            "EXT. THE WAREHOUSE — NIGHT",
            "INT. THE SAFE HOUSE — PRE-DAWN",
            "EXT. THE ROOFTOP — NIGHT",
            "INT. THE PRECINCT — NIGHT",
            "INT. THE PARKING GARAGE — NIGHT",
            "EXT. THE RIVER PATH — DUSK",
        ],
        "sfx": [
            "A radio hisses. Someone counts down from ten.",
            "Rain hammers a metal roof. A car door opens below.",
            "A phone buzzes on a table. No one looks at it.",
            "Footsteps split into two directions and one stops.",
            "A siren passes and does not fade.",
            "Something heavy is dragged across concrete.",
        ],
        "object": "a burner phone",
        "object_action": "finds a burner phone in a bag that should hold only money",
        "anchor": "the warehouse",
        "blocker": "The exit route burns",
        "discovery_title": "What the job kept",
        "discovery": "A second set of records contradicts the official story",
    },
    "speculative": {
        "titles": ["After the Signal", "The Quiet Zone", "What We Owe the Dark", "The Last Broadcast", "Terms of Survival", "The House That Kept Us"],
        "locations": [
            "INT. THE COMPOUND — NIGHT",
            "EXT. THE PERIMETER — PRE-DAWN",
            "INT. THE CONTROL ROOM — NIGHT",
            "EXT. THE DEAD FIELD — DUSK",
            "INT. THE SUPPLY BAY — NIGHT",
            "EXT. THE WALL — NIGHT",
        ],
        "sfx": [
            "The generator stutters. Every light holds its breath.",
            "A siren loops in the distance, too regular to be real.",
            "A radio picks up a voice that should not be on this frequency.",
            "Wind pushes grit against the shutters. Someone stops breathing.",
            "A timer clicks down in a room no one is supposed to enter.",
            "The wall hums. No one remembers it ever being silent.",
        ],
        "object": "a recorder that is still running",
        "object_action": "finds a recorder still running in a locked supply bay",
        "anchor": "the perimeter",
        "blocker": "The perimeter seals",
        "discovery_title": "What the signal kept",
        "discovery": "A recording contradicts everything the compound has been told",
    },
    "court": {
        "titles": ["The Shape of a Secret", "A Crown of Small Mercies", "The Last Good Night", "What the Court Kept", "Terms of the Bond", "The Winter Oath"],
        "locations": [
            "INT. THE THRONE ROOM — NIGHT",
            "INT. THE GARDEN — PRE-DAWN",
            "EXT. THE COURTYARD — DUSK",
            "INT. THE SOLAR — NIGHT",
            "INT. THE ARCHIVE — NIGHT",
            "EXT. THE CLIFF — NIGHT",
        ],
        "sfx": [
            "Silk drags across marble. The court goes still.",
            "A bell rings somewhere under the floor.",
            "Rain falls on glass. A door is barred from the outside.",
            "A blade is set down very carefully.",
            "The candles gutter. No one moves to relight them.",
            "A horn sounds once beyond the wall.",
        ],
        "object": "a sealed writ",
        "object_action": "finds a sealed writ hidden inside a ceremonial gift",
        "anchor": "the court",
        "blocker": "The court is sealed for the night",
        "discovery_title": "What the court kept",
        "discovery": "A public record contradicts the court's version of the night",
    },
    "cozy": {
        "titles": ["A Small Unforgivable Thing", "The House That Kept Us", "What the Woods Kept", "The Last Tea", "Terms of the Town", "The Quiet Season"],
        "locations": [
            "INT. THE TEA SHOP — NIGHT",
            "INT. THE COTTAGE — PRE-DAWN",
            "EXT. THE WOODS — DUSK",
            "INT. THE TOWN HALL — NIGHT",
            "EXT. THE LANE — NIGHT",
            "INT. THE TEA SHOP — NIGHT",
        ],
        "sfx": [
            "A kettle boils. Something taps at the window.",
            "Rain drips from the eaves. The lamp flickers once.",
            "A bicycle bell sounds far too late at night.",
            "The floorboards settle. A cup moves on its own.",
            "A dog barks once, then refuses to make another sound.",
            "Wind moves through the woods like a held breath.",
        ],
        "object": "a key with no lock",
        "object_action": "finds a key with no lock in the back of a tea tin",
        "anchor": "the woods",
        "blocker": "The lane floods",
        "discovery_title": "What the woods kept",
        "discovery": "A town record contradicts the story everyone grew up with",
    },
}

_DIGITAL_ENGINES = {"influencer-mystery", "celebrity-romance"}
_ACADEMY_ENGINES = {"dark-academia", "campus-rivals", "murder-friend-group"}
_CRIME_ENGINES = {"crime-emotional", "heist-found-family", "revenge-social-commentary", "romance-thriller"}
_SPECULATIVE_ENGINES = {"dystopian-found-family", "reality-death-game", "time-loop-romance"}
_COURT_ENGINES = {"romantasy-court", "supernatural-romance"}
_COZY_ENGINES = {"cozy-supernatural", "romance-mystery", "fake-dating"}


def _world_pack(series: SeriesBible) -> dict[str, object]:
    engine = series.engine_id or ""
    if engine in _DIGITAL_ENGINES:
        return WORLD_PACKS["digital"]
    if engine in _ACADEMY_ENGINES:
        return WORLD_PACKS["academy"]
    if engine in _CRIME_ENGINES:
        return WORLD_PACKS["crime"]
    if engine in _SPECULATIVE_ENGINES:
        return WORLD_PACKS["speculative"]
    if engine in _COURT_ENGINES:
        return WORLD_PACKS["court"]
    if engine in _COZY_ENGINES:
        return WORLD_PACKS["cozy"]
    return WORLD_PACKS["gothic"]


def _hash_index(text: str, size: int) -> int:
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:6], 16) % size


def _leads(characters: CharacterBible) -> tuple[Character, Character]:
    if len(characters.characters) >= 2:
        return characters.characters[0], characters.characters[1]
    if len(characters.characters) == 1:
        only = characters.characters[0]
        other = Character(
            id=f"{only.id}-counterpart",
            name="Rowan Vale",
            role="co-lead",
            voice="warm-male",
            archetype="The one who stayed",
            visual_prompt="A guarded figure in a dark coat, half-lit in a doorway, cinematic 35mm",
        )
        return only, other
    first = Character(
        id="mara-voss",
        name="Mara Voss",
        role="lead",
        voice="smoky-female",
        archetype="The one who came back",
        visual_prompt="A weathered woman in a black coat on a fog-bound pier, cinematic 35mm",
    )
    second = Character(
        id="elias-thorne",
        name="Elias Thorne",
        role="co-lead",
        voice="crisp-male",
        archetype="The one who never left",
        visual_prompt="A composed man in a linen suit in a gothic doorway, cinematic 35mm",
    )
    return first, second


# --------------------------------------------------------------------- bible
def demo_series(brief: EpisodeBrief, current: SeriesBible, history: list[dict]) -> SeriesBible:
    bible = current.model_copy(deep=True)
    if not bible.title or bible.title == "Untitled Series":
        bible.title = "The Salt House"
        bible.logline = (
            "A salvage diver returns to the island that drowned her sister — and to the "
            "heir whose family owns the tide."
        )
        bible.premise = (
            bible.logline
            + " Every tide pulls up another piece of the night her sister vanished."
        )
    bible.genre = brief.formula or bible.genre or "Dark romantic suspense"
    bible.tone = brief.tone or bible.tone or "Salt-bitten gothic"
    if not bible.world_rules:
        bible.world_rules = [
            "The island is cut off twice a day by the tide.",
            "The family that owns the island owns the story the island tells itself.",
            "Nothing recovered from the water is unconnected to the missing sister.",
        ]
    if not bible.season_arc:
        bible.season_arc = [
            "Accept the job that should have been refused.",
            "Forced proximity makes hatred expensive.",
            "A recovered object contradicts the official story.",
            "An outside claim on the lead threatens the partnership.",
            "The truth of the missing night begins to surface.",
            "Betrayal: the one who seemed honest has been protecting someone else.",
        ]
    if not bible.motifs:
        bible.motifs = ["tide tables", "locked boxes", "inherited debt", "salt"]
    return bible


def demo_characters(
    brief: EpisodeBrief, series: SeriesBible, current: CharacterBible, outline_markdown: str = ""
) -> CharacterBible:
    if current.characters:
        bible = current.model_copy(deep=True)
        character_archetypes = tuple(
            archetype for archetype in VOICE_ARCHETYPES if archetype != "neutral"
        )
        for character in bible.characters:
            voice = archetype_for(character.voice)
            if voice == "neutral" or voice not in VOICE_ARCHETYPES:
                voice = character_archetypes[
                    _hash_index(character.id, len(character_archetypes))
                ]
            character.voice = voice
        return bible
    first, second = _leads(current)
    return CharacterBible(
        characters=[first, second],
        dynamics=[
            f"{first.name} and {second.name} want incompatible versions of the same truth.",
            "Neither of them trusts the other's version of the missing night.",
        ],
    )


# ------------------------------------------------------------------- outline
def demo_outlines(
    *,
    brief: EpisodeBrief,
    series: SeriesBible,
    characters: CharacterBible,
    history: list[dict],
    iteration: int,
    feedback: str,
    count: int,
) -> OutlineCandidates:
    lead_a, lead_b = _leads(characters)
    world = _world_pack(series)
    title_pool = list(world["titles"])
    titles = title_pool[(iteration * count) % len(title_pool) :] + title_pool
    thread_note = (
        f" The open thread '{brief.open_threads[0]}' bends back into the story."
        if brief.open_threads
        else ""
    )
    candidates: list[Outline] = []
    for candidate_index in range(max(1, count)):
        title = titles[candidate_index % len(titles)]
        variant = candidate_index % 2
        if variant == 0:
            cold_open = (
                f"{lead_a.name} {world['object_action']}. "
                f"{lead_b.name} arrives too late to stop the crowd from seeing it."
            )
            approach = "A linear pressure cooker: every scene tightens the trap."
        else:
            cold_open = (
                f"{lead_b.name} rehearses a lie in the mirror, then says it to "
                f"{lead_a.name}'s face — and she smiles like she has already heard it."
            )
            approach = "A duel of half-truths: begin with the lie, end with its cost."

        cliffhanger = (
            f"{lead_b.name} hands {lead_a.name} proof that someone else was at "
            f"{world['anchor']} the night everything went wrong — and that {lead_a.name} "
            "has been protecting the wrong person ever since."
        )
        if brief.open_threads:
            cliffhanger = f"{cliffhanger} The thread '{brief.open_threads[0]}' finally snaps."

        beats = [
            OutlineBeat(
                index=1,
                title="Cold open: the object",
                summary=cold_open,
                purpose="hook — force a public commitment before either can retreat",
                approx_minutes=max(1.5, brief.target_length_minutes * 0.13),
            ),
            OutlineBeat(
                index=2,
                title="Forced proximity",
                summary=(
                    f"{world['blocker']}. {lead_a.name} and {lead_b.name} are trapped together "
                    "with a problem neither can solve alone. Ninety seconds of honesty becomes "
                    "an hour they will both deny."
                ),
                purpose="escalate — make cooperation unavoidable and dangerous",
                approx_minutes=max(2.0, brief.target_length_minutes * 0.18),
            ),
            OutlineBeat(
                index=3,
                title="The bargain",
                summary=(
                    f"{brief.goal}. The deal gives {lead_a.name} access and {lead_b.name} "
                    "deniability, and puts them in the same room at the worst possible time."
                ),
                purpose="turn — the goal is achieved and immediately costs more than it paid",
                approx_minutes=max(2.0, brief.target_length_minutes * 0.2),
            ),
            OutlineBeat(
                index=4,
                title=str(world["discovery_title"]),
                summary=(
                    f"{world['discovery']} and gives the person who wants {lead_b.name} "
                    f"silent a reason to move. {lead_a.name} notices the first crack in the "
                    "other's composure." + thread_note
                ),
                purpose="reveal — convert information into leverage",
                approx_minutes=max(2.0, brief.target_length_minutes * 0.2),
            ),
            OutlineBeat(
                index=5,
                title="The reversal",
                summary=(
                    "A gesture that looked like care is revealed as long planning. One of them "
                    "has been three moves ahead, and the audience cannot yet tell whether it was "
                    "cruelty or protection."
                ),
                purpose="reversal — re-read every earlier kindness",
                approx_minutes=max(2.0, brief.target_length_minutes * 0.18),
            ),
        ]
        candidates.append(
            Outline(
                title=title,
                logline=(
                    f"{lead_a.name} and {lead_b.name} are forced to depend on each other while "
                    f"one of them quietly decides how much of the truth the other can survive."
                ),
                hook=(
                    f"Within thirty seconds, {lead_a.name} has broken into {lead_b.name}'s "
                    f"space at {world['anchor']} — or been let in, which is worse."
                ),
                cold_open=cold_open,
                beats=beats,
                cliffhanger=cliffhanger,
                threads_planted=list(brief.open_threads) + [cliffhanger],
                threads_resolved=list(brief.open_threads[:1]),
                estimated_runtime_minutes=brief.target_length_minutes,
            )
        )
        _ = approach
    return OutlineCandidates(candidates=candidates)


def demo_outline_review(candidates: list[Outline], iteration: int = 0) -> OutlineReview:
    scores = []
    for index, candidate in enumerate(candidates):
        overall = 8.9 - index * 0.4
        scores.append(
            OutlineScore(
                candidate_index=index,
                title=candidate.title,
                hook=min(9.6, overall + 0.2),
                tension=overall,
                continuity=min(9.8, overall + 0.4),
                formula_fit=overall,
                cliffhanger=min(9.6, overall + 0.1),
                pacing=overall - 0.2,
                overall=overall,
                verdict="Ready to produce." if index == 0 else "Strong, but the colder opening wins.",
            )
        )
    return OutlineReview(
        scores=scores,
        winner_index=0,
        feedback=(
            "Sharpen the first thirty seconds: put the object in someone's hand before the "
            "first line of dialogue."
            if iteration == 0
            else "Demo review: outline cleared the quality bar."
        ),
    )


# -------------------------------------------------------------------- script
def demo_script(
    *,
    brief: EpisodeBrief,
    series: SeriesBible,
    characters: CharacterBible,
    outline: Outline,
    feedback: str = "",
) -> str:
    lead_a, lead_b = _leads(characters)
    world = _world_pack(series)
    locations = list(world["locations"])
    sfx = list(world["sfx"])
    names = {"A": lead_a.name.upper(), "B": lead_b.name.upper()}
    beats = outline.beats[: max(4, min(5, len(outline.beats)))]
    lines: list[str] = [f"# {outline.title}", ""]
    for index, beat in enumerate(beats):
        scene_number = index + 1
        if index == 0:
            lines.append("## COLD OPEN")
        lines.append(f"[SCENE {scene_number} — {locations[index % len(locations)]}]")
        lines.append(f"(SFX: {sfx[index % len(sfx)]})")
        lines.append(f"NARRATOR: {beat.summary}")
        pool = DIALOGUE_POOL[index % len(DIALOGUE_POOL)]
        for turn, (speaker, text) in enumerate(pool):
            if turn == 2:
                lines.append(f"({DIRECTIONS[index % len(DIRECTIONS)]})")
            lines.append(f"{names[speaker]}: {text}")
        lines.append("")
    lines.append("## THE TURN")
    final_scene = len(beats) + 1
    lines.append(f"[SCENE {final_scene} — {locations[final_scene % len(locations)]}]")
    lines.append(f"(SFX: {sfx[final_scene % len(sfx)]})")
    lines.append(f"NARRATOR: {outline.cliffhanger}")
    lines.append(f"{names['A']}: Tell me you didn't.")
    lines.append(f"{names['B']}: ...I can't.")
    lines.append("")
    script = "\n".join(lines)
    if feedback:
        script = script.replace(
            f"(SFX: {sfx[0]})",
            f"(SFX: {sfx[0]} The room remembers what was said last time.)",
            1,
        )
    return script


def demo_continuity(script: str) -> ContinuityReport:
    return ContinuityReport(
        passed=True,
        issues=[],
        summary=(
            f"Demo continuity pass across {word_count(script)} words: voices, timeline and "
            "canonical facts are consistent."
        ),
    )


def demo_polished(script: str) -> str:
    return script


def demo_critic(script: str, target_words: int) -> CriticReport:
    length_penalty = 0.0 if word_count(script) >= target_words * 0.5 else 0.15
    overall = round(8.8 - length_penalty, 1)
    return CriticReport(
        pacing=8.7,
        tension=8.9,
        dialogue=8.6,
        emotional_payoff=8.5,
        continuity=9.2,
        cliffhanger=9.1,
        overall=overall,
        passed=True,
        strengths=[
            "The cold open commits both leads to a public problem.",
            "The cliffhanger re-reads an earlier kindness as strategy.",
        ],
        improvements=["In a real run, the middle bargain could breathe one scene longer."],
        feedback="Demo QC: no blocking notes.",
    )


# ------------------------------------------------------------------ tts cast
def demo_tts_script(
    script: str,
    title: str,
    characters: CharacterBible,
    *,
    provider: str = "elevenlabs",
    voice_map: dict[str, str] | None = None,
    narrator_voice: str | None = None,
    single_narrator: bool = False,
) -> TTSScript:
    cast = dict(voice_map or {})
    if not cast:
        cast = resolve_cast(
            provider,
            list(characters.characters),
            {},
            single_narrator=single_narrator,
        )
    narrator = narrator_voice or cast.get("NARRATOR") or default_narrator_voice(provider)
    voice_by_name = {
        character.name.upper(): cast.get(character.name.upper()) or cast.get(character.id)
        for character in characters.characters
    }
    segments: list[TTSSegment] = []
    pending_direction = ""
    scene_break = False

    def add(speaker: str, text: str, direction: str = "", pause: int = 320) -> None:
        cleaned = clean_spoken_text(text)
        if not cleaned:
            return
        upper = speaker.upper()
        if upper in NARRATOR_NAMES:
            resolved = "NARRATOR"
            voice = narrator
        elif single_narrator:
            resolved = upper
            voice = narrator
        else:
            resolved = upper
            voice = voice_by_name.get(upper) or resolve_character_voice(provider, "neutral")
        for chunk in split_sentences(cleaned, 700):
            segments.append(
                TTSSegment(
                    id=len(segments) + 1,
                    speaker=resolved,
                    voice=voice,
                    text=chunk,
                    direction=direction,
                    pause_after_ms=pause,
                )
            )

    for raw_line in script.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[SCENE") or line.startswith("["):
            if segments:
                segments[-1].pause_after_ms = 1000
            scene_break = True
            continue
        if line.startswith("(") and line.endswith(")"):
            parenthetical = line[1:-1].strip()
            if parenthetical.lower().startswith("sfx:"):
                # Sound cues are rendered by the sound-design pass, not performed.
                pending_direction = ""
            else:
                pending_direction = parenthetical[:120]
            continue
        match = SPEAKER_RE.match(line)
        if match:
            speaker, text = match.group(1), match.group(2)
        else:
            speaker, text = "NARRATOR", line
        pause = 950 if scene_break else 320
        add(speaker, text, pending_direction, pause)
        pending_direction = ""
        scene_break = False

    if not segments:
        add("NARRATOR", title)
    return normalize_tts_script(
        TTSScript(title=title, segments=segments),
        characters,
        provider=provider,
        voice_map=cast,
        single_narrator=single_narrator,
    )


# ------------------------------------------------------------------ visuals
def demo_scene_plan(
    *,
    outline: Outline,
    series: SeriesBible,
    characters: CharacterBible,
    max_scenes: int,
) -> ScenePlan:
    count = max(3, min(max_scenes, len(outline.beats) + 1))
    motions = ["zoom_in", "pan_right", "zoom_out", "pan_left"]
    cast = characters.characters
    scenes: list[SceneVisual] = []
    for index in range(count):
        beat = outline.beats[index % len(outline.beats)]
        character = cast[index % len(cast)] if cast else None
        subject = (
            f"{character.name}: {character.visual_prompt}"
            if character and character.visual_prompt
            else beat.summary
        )
        scenes.append(
            SceneVisual(
                id=index + 1,
                title=beat.title,
                prompt=(
                    f"{beat.summary} Featuring {subject}. "
                    f"Look: {series.visual_signature or series.tone or 'cinematic, moody'}. "
                    "Wide 16:9 cinematic still, practical light, no text, no watermark."
                ),
                motion=motions[index % len(motions)],
                source_beat=beat.title,
            )
        )
    return ScenePlan(scenes=scenes)


def demo_scene_prompt_is_clean(prompt: str) -> bool:
    return "no text" in prompt.lower()
