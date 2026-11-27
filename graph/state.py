"""The shared graph state.

LangGraph merges node return values into this TypedDict.  ``logs``, ``approvals``
and ``media_notes`` accumulate; everything else is last-write-wins.
"""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class EpisodeState(TypedDict, total=False):
    # identity / inputs
    episode_id: str
    series_id: str
    episode_number: int | None
    brief: dict[str, Any]
    title: str
    series_bible: dict[str, Any]
    character_bible: dict[str, Any]
    history: list[dict[str, Any]]

    # outline loop
    outline_candidates: list[dict[str, Any]]
    selected_outline: dict[str, Any]
    outline_markdown: str
    outline_review: dict[str, Any]
    outline_iteration: int
    outline_feedback: str
    outline_edited: bool

    # script loop
    script: str
    polished_script: str
    continuity_report: dict[str, Any]
    qc_report: dict[str, Any]
    qc_score: float
    script_iteration: int
    script_feedback: str

    # production
    tts_script: dict[str, Any]
    tts_segments: list[dict[str, Any]]
    audio_path: str
    audio_duration: float
    narration_available: bool
    media_notes: Annotated[list[str], operator.add]
    scene_plan: dict[str, Any]
    images: list[dict[str, Any]]
    video_path: str
    thumbnail_path: str
    package: dict[str, Any]
    word_count: int

    # human gates
    gate_decision: str
    visual_feedback: str
    media_feedback: str
    approvals: Annotated[list[dict[str, Any]], operator.add]

    # lifecycle
    status: str
    stage: str
    error: str
    logs: Annotated[list[dict[str, Any]], operator.add]
