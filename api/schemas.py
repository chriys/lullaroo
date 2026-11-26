"""Request bodies for the studio API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

GateAction = Literal[
    "approve",
    "edit",
    "regenerate",
    "regenerate_visuals",
    "regenerate_audio",
    "revise",
    "reject",
]


class CreateEpisodeRequest(BaseModel):
    formula: str = Field(min_length=2, max_length=160)
    goal: str = Field(min_length=8, max_length=2000)
    target_length_minutes: int = Field(default=15, ge=5, le=30)
    tone: str = Field(default="Dark romantic suspense", min_length=2, max_length=120)
    open_threads: list[str] = Field(default_factory=list, max_length=8)
    title_hint: str | None = Field(default=None, max_length=120)


class ResumeRequest(BaseModel):
    action: GateAction = "approve"
    content: str | None = Field(default=None, max_length=200_000)
    notes: str | None = Field(default=None, max_length=4000)
