"""Canonical data contracts shared by agents, persistence and the API.

These models double as the JSON schemas handed to the LLM, so field names and
descriptions are part of the prompt surface.  Keep them descriptive and stable.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

# Narration providers the studio can render with.  The human picks one per
# episode; the cast stores a provider-neutral *archetype* so a series can move
# between providers without losing its casting intent.
TTS_PROVIDERS = ("elevenlabs", "google_chirp3")
TTSProvider = Literal["elevenlabs", "google_chirp3"]
NarrationStyleId = Literal["documentary", "theatrical", "intimate"]
NARRATION_STYLE_IDS: tuple[str, ...] = ("documentary", "theatrical", "intimate")

VOICE_ARCHETYPES = (
    "warm-female",
    "bright-female",
    "smoky-female",
    "youthful-female",
    "gravel-female",
    "warm-male",
    "deep-male",
    "crisp-male",
    "gravel-male",
    "youthful-male",
    "neutral",
)

Motion = Literal["zoom_in", "zoom_out", "pan_left", "pan_right"]
Severity = Literal["low", "medium", "high"]


class EpisodeBrief(BaseModel):
    """What the human director asks for when starting an episode."""

    formula: str = Field(description="Genre / formula, e.g. 'Enemies-to-lovers, dark romantic suspense'")
    goal: str = Field(description="The dramatic job of this episode")
    target_length_minutes: int = Field(default=15, ge=3, le=45)
    tone: str = Field(default="Dark romantic suspense")
    open_threads: list[str] = Field(default_factory=list)
    title_hint: str | None = None
    tts_provider: TTSProvider | None = Field(
        default=None,
        description="Narration provider chosen by the director: elevenlabs or google_chirp3",
    )
    voice_cast: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "The director's narrator pick, as {\"NARRATOR\": voice id}. Lullaroo renders "
            "every episode with one voice, so any other entry is dropped."
        ),
    )
    narration_style: NarrationStyleId = Field(
        default="documentary",
        description=(
            "How the one narrator performs: documentary (measured, observational), "
            "theatrical (big character shifts, dramatic pauses) or intimate (close, hushed)."
        ),
    )
    announce_speakers: bool = Field(
        default=True,
        description="The narrator says a character's name before they speak.",
    )
    storytelling: Literal["immersive", "cinema"] = Field(
        default="immersive",
        description=(
            "immersive: an audio novel, the narrator describes everything continuously; "
            "cinema: led by dialogue and sound, with little narration"
        ),
    )
    also_languages: list[Literal["en", "fr"]] = Field(
        default_factory=list,
        description="Languages to also produce this same script in once the episode ships.",
    )
    single_narrator: bool = Field(
        default=True,
        description=(
            "Always true: one narrator performs every role, documentary-style — pitch, pace "
            "and register shift by character and emotion instead of casting separate voices."
        ),
    )

    @model_validator(mode="after")
    def _one_voice(self) -> EpisodeBrief:
        # Older briefs may carry a per-character cast; keep only the narrator.
        narrator = self.voice_cast.get("NARRATOR") or self.voice_cast.get("narrator")
        self.voice_cast = {"NARRATOR": narrator} if narrator else {}
        self.single_narrator = True
        return self

    @property
    def target_words(self) -> int:
        # Spoken audio drama lands around 150 words per minute.
        return int(self.target_length_minutes * 150)


class Character(BaseModel):
    id: str = Field(description="stable kebab-case id, e.g. 'mara-voss'")
    name: str
    role: str = Field(description="lead, antagonist, confidant, guest…")
    age: str = ""
    archetype: str = ""
    voice: str = Field(
        default="warm-female",
        description=(
            "Provider-neutral casting archetype used to cast this role: "
            f"one of {VOICE_ARCHETYPES}. The episode's provider maps it to a real voice."
        ),
    )
    speech_patterns: str = Field(default="", description="rhythm, vocabulary, verbal tics")
    desire: str = ""
    fear: str = ""
    secret: str = ""
    relationships: dict[str, str] = Field(
        default_factory=dict, description="other character id → one-line dynamic"
    )
    arc_state: str = Field(default="", description="where this character stands right now")
    visual_prompt: str = Field(default="", description="reusable look description for image generation")
    history: list[str] = Field(
        default_factory=list,
        description=(
            "Episode-by-episode evolution, oldest first, e.g. 'Ep 3: learns the letter is "
            "forged'. Maintained by the studio — writers read it, never rewrite it."
        ),
    )


CHARACTER_HISTORY_LIMIT = 8


class PronunciationEntry(BaseModel):
    """How the narrator must say one word or name in a series."""

    term: str = Field(description="the word as written in scripts, e.g. 'Thorne'")
    say_as: str = Field(description="plain respelling the voice reads, e.g. 'Thorn'")
    note: str = ""
    locked: bool = Field(
        default=False,
        description="Locked once the pronunciation is right: it can no longer change.",
    )
    source: Literal["director", "suggested"] = Field(
        default="director",
        description="suggested entries come from the scout and are not spoken until accepted",
    )
    updated_at: str = ""


class PronunciationSuggestion(BaseModel):
    term: str = Field(description="the word exactly as written in the script")
    say_as: str = Field(description="plain-English respelling with stress, e.g. 'SHIV-awn'")
    reason: str = Field(default="", description="why a voice might get it wrong")


class PronunciationScan(BaseModel):
    suggestions: list[PronunciationSuggestion] = Field(default_factory=list)


class CharacterChange(BaseModel):
    """How one character moved during one episode."""

    character_id: str
    summary: str = Field(description="one sentence: what changed for them in this episode")
    arc_state: str = Field(default="", description="where they stand at the END of the episode")
    relationships: dict[str, str] = Field(
        default_factory=dict, description="other character id → updated one-line dynamic"
    )
    revealed: list[str] = Field(
        default_factory=list, description="secrets or facts about them revealed on air"
    )


class CharacterEvolution(BaseModel):
    changes: list[CharacterChange] = Field(default_factory=list)


class CharacterBible(BaseModel):
    characters: list[Character] = Field(default_factory=list)
    dynamics: list[str] = Field(default_factory=list)
    updated_at: str = ""

    def character_map(self) -> dict[str, Character]:
        return {character.id: character for character in self.characters}


class SeriesBible(BaseModel):
    title: str = "Untitled Series"
    language: Literal["en", "fr"] = Field(
        default="en", description="language the series is written and voiced in"
    )
    logline: str = ""
    premise: str = ""
    genre: str = ""
    tone: str = ""
    rating: str = "PG-13"
    engine_id: str = Field(default="custom", description="genre engine this series was grown from")
    audience: str = Field(default="Gen Z · 18–24", description="who the series is written for")
    platform: str = Field(default="Serialized audio drama", description="primary listening surface")
    format: str = Field(default="Daily audio drama · 15 min", description="release format")
    season_question: str = Field(
        default="", description="the question the whole season must answer"
    )
    episode_loop: str = Field(
        default="", description="the repeatable engine of each episode"
    )
    tropes: list[str] = Field(default_factory=list)
    visual_signature: str = Field(default="", description="recurring palette, lens and motifs")
    voice_signature: str = Field(default="", description="narration and sound design signature")
    content_notes: str = Field(default="", description="rating, warnings and audience guardrails")
    target_length_minutes: int = Field(default=15, ge=3, le=45)
    season_length: int = Field(default=8, ge=1, le=52)
    release_cadence: str = Field(default="daily")
    heat: int = Field(default=3, ge=0, le=5)
    tension: int = Field(default=4, ge=0, le=5)
    humor: int = Field(default=1, ge=0, le=5)
    world_rules: list[str] = Field(default_factory=list)
    season_arc: list[str] = Field(default_factory=list)
    motifs: list[str] = Field(default_factory=list)
    continuity_ledger: list[str] = Field(
        default_factory=list, description="one line per produced episode: what is now canon"
    )
    narrator_voices: dict[str, str] = Field(
        default_factory=dict,
        description="narration provider id → the voice id chosen for this series",
    )
    also_languages: list[Literal["en", "fr"]] = Field(
        default_factory=list,
        description="other languages each new episode is also produced in",
    )
    source_story: str = Field(
        default="",
        max_length=12000,
        description="the director's own story, when the series tells one: it outranks the plot",
    )
    translated_from: str = Field(
        default="", description="id of the series this one was translated from"
    )
    updated_at: str = ""


class ConceptLead(BaseModel):
    name: str = Field(description="full name, contemporary and specific")
    role: str = Field(default="lead", description="lead, co-lead, antagonist, confidant")
    age: str = Field(default="22", description="age or age range; leads must be adults 18+")
    archetype: str = Field(description="the story machine this person is")
    want: str = ""
    secret: str = ""
    chemistry: str = Field(description="why these two collide, not just why they are hot")
    speech: str = Field(default="", description="how they speak: rhythm, vocabulary")


class ConceptScores(BaseModel):
    hook: float = Field(ge=0, le=10)
    trope_clarity: float = Field(ge=0, le=10)
    emotional_pull: float = Field(ge=0, le=10)
    serial_engine: float = Field(ge=0, le=10)
    audience_fit: float = Field(ge=0, le=10)
    freshness: float = Field(ge=0, le=10)
    overall: float = Field(ge=0, le=10)


class SeriesConcept(BaseModel):
    """A greenlight-ready series idea, before the bibles are assembled."""

    engine_id: str
    title: str
    logline: str
    language: Literal["en", "fr"] = "en"
    promise: str = Field(description="the one-sentence promise a listener repeats")
    premise: str
    genre: str
    tone: str
    audience: str = "Gen Z · 18–24"
    platform: str = "Serialized audio drama"
    format: str = "Daily audio drama · 15 min"
    rating: str = "PG-13"
    heat: int = Field(default=3, ge=0, le=5)
    tension: int = Field(default=4, ge=0, le=5)
    humor: int = Field(default=1, ge=0, le=5)
    target_length_minutes: int = Field(default=15, ge=3, le=45)
    season_length: int = Field(default=8, ge=1, le=52)
    season_question: str = Field(description="the question the whole season must answer")
    episode_loop: str = Field(description="the repeatable engine of each episode")
    cliffhanger_style: str = ""
    tropes: list[str] = Field(default_factory=list)
    season_arc: list[str] = Field(min_length=1)
    world_rules: list[str] = Field(default_factory=list)
    motifs: list[str] = Field(default_factory=list)
    leads: list[ConceptLead] = Field(min_length=1, max_length=8)
    visual_signature: str = ""
    voice_signature: str = ""
    why_now: str = Field(default="", description="the audience tension this makes feel current")
    content_notes: str = ""
    scores: ConceptScores | None = None
    source_story: str = Field(default="", max_length=12000)


class EngineConcept(SeriesConcept):
    """A concept invented from a genre engine, held to a full season's needs."""

    season_arc: list[str] = Field(min_length=4)
    world_rules: list[str] = Field(min_length=3)
    leads: list[ConceptLead] = Field(min_length=2, max_length=4)
    scores: ConceptScores


class StoryPerson(BaseModel):
    name: str = Field(description="the name used in the story; a short label if it has none")
    role: str = Field(description="their place in the story, e.g. narrator, sister, neighbour")
    age: str = Field(default="", description="as told; empty when the story does not say")
    portrait: str = Field(description="who they are, only from what the story tells")
    want: str = Field(default="", description="what they want, as told or plainly implied")
    speech: str = Field(default="", description="how they speak: rhythm, vocabulary")
    bond: str = Field(default="", description="what ties them to the others")


class StoryPlan(BaseModel):
    """The director's own story, prepared for production without changing it."""

    title: str
    logline: str = Field(description="one sentence that says what the story is about")
    premise: str = Field(description="the situation, in 2-4 sentences, as the story tells it")
    genre: str
    tone: str
    rating: str = "PG-13"
    season_question: str = Field(description="the question that carries the listener to the end")
    episodes: list[str] = Field(
        min_length=1, description="one entry per episode: the part of the story it tells"
    )
    facts: list[str] = Field(
        default_factory=list, description="facts of the story no episode may contradict"
    )
    motifs: list[str] = Field(default_factory=list)
    people: list[StoryPerson] = Field(min_length=1, max_length=8)
    visual_signature: str = ""
    voice_signature: str = ""
    content_notes: str = ""
    heat: int = Field(default=1, ge=0, le=5)
    tension: int = Field(default=3, ge=0, le=5)
    humor: int = Field(default=1, ge=0, le=5)


class ConceptCandidates(BaseModel):
    concepts: list[EngineConcept] = Field(min_length=1, max_length=4)


class OutlineBeat(BaseModel):
    index: int
    title: str
    summary: str = Field(description="what happens, in 2-4 sentences")
    purpose: str = Field(default="", description="dramatic job: escalate, reveal, soften, turn")
    approx_minutes: float = 2.5


class Outline(BaseModel):
    title: str
    logline: str
    hook: str = Field(description="first 30 seconds — why the listener cannot leave")
    cold_open: str = Field(description="the cold open beat, vivid and specific")
    beats: list[OutlineBeat] = Field(min_length=3)
    cliffhanger: str = Field(description="the final turn that makes episode N+1 mandatory")
    threads_planted: list[str] = Field(default_factory=list)
    threads_resolved: list[str] = Field(default_factory=list)
    estimated_runtime_minutes: float = 15


class OutlineCandidates(BaseModel):
    candidates: list[Outline] = Field(min_length=1, max_length=4)


class OutlineScore(BaseModel):
    candidate_index: int
    title: str = ""
    hook: float = Field(ge=0, le=10)
    tension: float = Field(ge=0, le=10)
    continuity: float = Field(ge=0, le=10)
    formula_fit: float = Field(ge=0, le=10)
    cliffhanger: float = Field(ge=0, le=10)
    pacing: float = Field(ge=0, le=10)
    overall: float = Field(ge=0, le=10)
    verdict: str = ""


class OutlineReview(BaseModel):
    scores: list[OutlineScore]
    winner_index: int = Field(ge=0, description="index of the strongest candidate")
    feedback: str = Field(description="how to improve the next outline if nobody clears the bar")


class ContinuityIssue(BaseModel):
    severity: Severity
    where: str = Field(description="scene or line reference")
    issue: str
    fix: str = Field(description="a concrete correction the optimizer can apply")


class ContinuityReport(BaseModel):
    passed: bool
    issues: list[ContinuityIssue] = Field(default_factory=list)
    summary: str = ""


class CriticReport(BaseModel):
    pacing: float = Field(ge=0, le=10)
    tension: float = Field(ge=0, le=10)
    dialogue: float = Field(ge=0, le=10)
    emotional_payoff: float = Field(ge=0, le=10)
    continuity: float = Field(ge=0, le=10)
    cliffhanger: float = Field(ge=0, le=10)
    overall: float = Field(ge=0, le=10)
    passed: bool = False
    strengths: list[str] = Field(default_factory=list)
    improvements: list[str] = Field(default_factory=list)
    feedback: str = Field(default="", description="specific rewrite instructions if not passing")


class TTSSegment(BaseModel):
    id: int = 0
    speaker: str = "NARRATOR"
    voice: str = Field(
        default="",
        description="Provider voice id assigned by the audio director from the cast map",
    )
    text: str
    direction: str = Field(
        default="",
        description="Acting note that drives emotion; never spoken",
    )
    pause_after_ms: int = Field(default=280, ge=0, le=3000)
    kind: Literal["line", "announce"] = Field(
        default="line",
        description="line: words from the script; announce: the narrator naming the next speaker",
    )


class TTSScript(BaseModel):
    title: str = ""
    segments: list[TTSSegment] = Field(min_length=1)


class SceneVisual(BaseModel):
    id: int = 0
    title: str
    prompt: str = Field(description="cinematic still prompt: subject, light, lens, mood, no text")
    motion: Motion = "zoom_in"
    source_beat: str = ""


class ScenePlan(BaseModel):
    scenes: list[SceneVisual] = Field(min_length=1, max_length=8)


class EpisodeManifest(BaseModel):
    episode_id: str
    series_id: str = ""
    episode_number: int | None = None
    title: str
    series_title: str = ""
    logline: str = ""
    genre: str = ""
    tone: str = ""
    created_at: str = ""
    duration_seconds: float = 0.0
    word_count: int = 0
    files: list[dict[str, str]] = Field(default_factory=list)
    engine: dict[str, str] = Field(default_factory=dict)


# --------------------------------------------------------------------- sound
SFXKind = Literal["one_shot", "ambience"]


class SFXCue(BaseModel):
    """One planned sound event, already timed against the narration."""

    id: str
    kind: SFXKind = "one_shot"
    prompt: str
    scene: int | None = None
    source_line: str = ""
    anchor_segment_id: int | None = None
    start_s: float = 0.0
    end_s: float | None = None
    duration_s: float = 5.0
    gain_db: float = -7.0
    fade_in_s: float = 0.0
    fade_out_s: float = 0.2
    loop: bool = False
    duck: bool = False
    seed: int = -1


class SFXPlan(BaseModel):
    version: int = 1
    engine: str = "stable-audio-3"
    model: str = "small-sfx"
    episode_duration_s: float = 0.0
    cues: list[SFXCue] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class SFXAsset(BaseModel):
    cue_id: str
    kind: SFXKind = "one_shot"
    path: str
    prompt: str = ""
    duration_s: float = 0.0
    seed: int = -1
    model: str = ""
    sha256: str = ""
    bytes: int = 0
    source: Literal["generated", "cache"] = "generated"


class SFXManifest(BaseModel):
    available: bool = False
    model: str = ""
    generated_at: str = ""
    attribution: str = "Powered by Stability AI"
    license: str = "Stability AI Community License"
    mix_path: str = ""
    narration_path: str = ""
    loudness_lufs: float = -16.0
    assets: list[SFXAsset] = Field(default_factory=list)
    skipped: list[dict[str, str]] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class ApprovalRecord(BaseModel):
    gate: str
    action: str
    notes: str = ""
    at: str = ""


class LineDirection(BaseModel):
    n: int = Field(description="line number from the numbered script")
    direction: str = Field(default="", description="short acting note, max 10 words")
    pause_after_ms: int | None = Field(default=None, ge=0, le=3000)


class LineDirections(BaseModel):
    lines: list[LineDirection] = Field(default_factory=list)
