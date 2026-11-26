"""Canonical data contracts shared by agents, persistence and the API.

These models double as the JSON schemas handed to the LLM, so field names and
descriptions are part of the prompt surface.  Keep them descriptive and stable.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TTS_VOICES = ("alloy", "echo", "fable", "onyx", "nova", "shimmer")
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
    voice: str = Field(default="shimmer", description=f"TTS voice, one of {TTS_VOICES}")
    speech_patterns: str = Field(default="", description="rhythm, vocabulary, verbal tics")
    desire: str = ""
    fear: str = ""
    secret: str = ""
    relationships: dict[str, str] = Field(
        default_factory=dict, description="other character id → one-line dynamic"
    )
    arc_state: str = Field(default="", description="where this character stands right now")
    visual_prompt: str = Field(default="", description="reusable look description for image generation")


class CharacterBible(BaseModel):
    characters: list[Character] = Field(default_factory=list)
    dynamics: list[str] = Field(default_factory=list)
    updated_at: str = ""

    def character_map(self) -> dict[str, Character]:
        return {character.id: character for character in self.characters}


class SeriesBible(BaseModel):
    title: str = "Untitled Series"
    logline: str = ""
    premise: str = ""
    genre: str = ""
    tone: str = ""
    rating: str = "PG-13"
    world_rules: list[str] = Field(default_factory=list)
    season_arc: list[str] = Field(default_factory=list)
    motifs: list[str] = Field(default_factory=list)
    continuity_ledger: list[str] = Field(
        default_factory=list, description="one line per produced episode: what is now canon"
    )
    updated_at: str = ""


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
    voice: str = Field(default="onyx", description=f"one of {TTS_VOICES}")
    text: str
    direction: str = Field(default="", description="delivery note; never spoken")
    pause_after_ms: int = Field(default=280, ge=0, le=3000)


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


class ApprovalRecord(BaseModel):
    gate: str
    action: str
    notes: str = ""
    at: str = ""
