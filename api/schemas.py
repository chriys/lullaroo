"""Request bodies for the studio API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from memory.models import SeriesConcept

GateAction = Literal[
    "approve",
    "edit",
    "regenerate",
    "regenerate_visuals",
    "regenerate_audio",
    "regenerate_sound",
    "revise",
    "reject",
]


class CreateEpisodeRequest(BaseModel):
    series_id: str | None = Field(default=None, min_length=2, max_length=80)
    formula: str = Field(min_length=2, max_length=160)
    goal: str = Field(min_length=8, max_length=2000)
    target_length_minutes: int = Field(default=15, ge=5, le=30)
    tone: str = Field(default="Dark romantic suspense", min_length=2, max_length=120)
    open_threads: list[str] = Field(default_factory=list, max_length=8)
    title_hint: str | None = Field(default=None, max_length=120)
    tts_provider: Literal["elevenlabs", "google_chirp3"] | None = None
    narrator_voice: str | None = Field(
        default=None,
        max_length=120,
        description="Provider voice id for the one narrator who performs every role.",
    )
    narration_style: Literal["documentary", "theatrical", "intimate"] = Field(
        default="documentary",
        description="How the narrator performs: documentary, theatrical or intimate.",
    )
    announce_speakers: bool = Field(
        default=True, description="The narrator says a character's name before they speak."
    )
    storytelling: Literal["immersive", "cinema"] = Field(
        default="immersive", description="An audio novel led by the narrator, or audio cinema."
    )
    also_languages: list[Literal["en", "fr"]] = Field(
        default_factory=list,
        max_length=2,
        description="Also produce the same script in these languages once it ships.",
    )


class ConceptIdeasRequest(BaseModel):
    engine_ids: list[str] = Field(min_length=1, max_length=2)
    audience: str = Field(default="Gen Z · 18–24", min_length=2, max_length=120)
    platform: str = Field(default="Serialized audio drama", min_length=2, max_length=120)
    target_length_minutes: int = Field(default=15, ge=5, le=30)
    season_length: int = Field(default=8, ge=4, le=24)
    heat: int = Field(default=3, ge=0, le=5)
    tension: int = Field(default=4, ge=0, le=5)
    humor: int = Field(default=1, ge=0, le=5)
    notes: str = Field(default="", max_length=2000)
    language: Literal["en", "fr"] = "en"


class OwnStoryRequest(BaseModel):
    story: str = Field(min_length=80, max_length=12000)
    title: str = Field(default="", max_length=140)
    audience: str = Field(default="Everyone", min_length=2, max_length=120)
    platform: str = Field(default="Serialized audio drama", min_length=2, max_length=120)
    target_length_minutes: int = Field(default=10, ge=5, le=30)
    season_length: int = Field(default=1, ge=1, le=24)
    notes: str = Field(default="", max_length=2000)
    language: Literal["en", "fr"] = "en"


class CreateSeriesRequest(BaseModel):
    concept: SeriesConcept
    tts_provider: Literal["elevenlabs", "google_chirp3"] | None = None
    narrator_voice: str | None = Field(
        default=None, max_length=120, description="The series narrator, heard in every episode."
    )


class UpdateSeriesRequest(BaseModel):
    status: Literal["developing", "active", "archived"] | None = None
    title: str | None = Field(default=None, min_length=1, max_length=140)
    logline: str | None = Field(default=None, max_length=400)
    audience: str | None = Field(default=None, max_length=120)
    platform: str | None = Field(default=None, max_length=120)
    release_cadence: str | None = Field(default=None, max_length=80)
    language: Literal["en", "fr"] | None = None
    tts_provider: Literal["elevenlabs", "google_chirp3"] | None = None
    narrator_voice: str | None = Field(
        default=None, max_length=120, description="Empty string clears the series voice."
    )


class VoicePreviewRequest(BaseModel):
    voice: str = Field(min_length=1, max_length=120)
    tts_provider: Literal["elevenlabs", "google_chirp3"] | None = None
    language: Literal["en", "fr"] = "en"
    text: str | None = Field(
        default=None, max_length=240, description="Line to read; defaults to a short sample."
    )


class EpisodeVersionRequest(BaseModel):
    language: Literal["en", "fr"]


class TranslateSeriesRequest(BaseModel):
    language: Literal["en", "fr"]


class PronunciationRequest(BaseModel):
    say_as: str = Field(min_length=1, max_length=160, description="plain respelling, e.g. 'Thorn'")
    note: str = Field(default="", max_length=300)


class PronunciationLockRequest(BaseModel):
    locked: bool


class PronunciationSuggestRequest(BaseModel):
    episode_id: str | None = Field(
        default=None,
        max_length=40,
        description="Episode whose script to scan; defaults to the series' latest script.",
    )


class PronunciationPreviewRequest(BaseModel):
    term: str = Field(min_length=1, max_length=80)
    say_as: str | None = Field(
        default=None,
        max_length=160,
        description="Respelling to try. Defaults to the saved entry, then the plain word.",
    )
    sample: str | None = Field(
        default=None,
        max_length=300,
        description="Sentence to read; defaults to the term on its own.",
    )
    tts_provider: Literal["elevenlabs", "google_chirp3"] | None = None
    narrator_voice: str | None = Field(default=None, max_length=120)


class RollbackCharactersRequest(BaseModel):
    snapshot_id: int = Field(ge=1)


class EditCharacterRequest(BaseModel):
    arc_state: str | None = Field(default=None, max_length=2000)
    desire: str | None = Field(default=None, max_length=1000)
    fear: str | None = Field(default=None, max_length=1000)
    secret: str | None = Field(default=None, max_length=1000)
    relationships: dict[str, str] | None = Field(default=None, max_length=32)
    note: str = Field(default="", max_length=500, description="Why the director made the change")


class RerunEpisodeRequest(BaseModel):
    snapshot_id: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Character snapshot to start from. Defaults to the cast as it stood going into "
            "the original episode."
        ),
    )


class ResumeRequest(BaseModel):
    action: GateAction = "approve"
    content: str | None = Field(default=None, max_length=200_000)
    notes: str | None = Field(default=None, max_length=4000)
