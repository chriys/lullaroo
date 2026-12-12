"""Conditional-edge logic. Pure functions of state, easy to unit test."""

from __future__ import annotations

from typing import Any

from core.config import Settings
from graph.state import EpisodeState


def _action(state: EpisodeState) -> str:
    return state.get("gate_decision") or "approve"


def after_outline(settings: Settings):
    def route(state: EpisodeState) -> str:
        review: dict[str, Any] = state.get("outline_review") or {}
        scores = review.get("scores") or []
        best = max((float(item.get("overall", 0)) for item in scores), default=0.0)
        iteration = int(state.get("outline_iteration", 1))
        if best >= settings.outline_score_threshold or iteration >= settings.max_outline_iterations:
            return "outline_gate"
        return "plotter"

    return route


def after_outline_gate(state: EpisodeState) -> str:
    action = _action(state)
    if action == "reject":
        return "cancelled"
    if action == "regenerate":
        return "plotter"
    return "character_bible"


def after_quality(settings: Settings):
    def route(state: EpisodeState) -> str:
        report: dict[str, Any] = state.get("qc_report") or {}
        if report.get("passed"):
            return "script_gate"
        if int(state.get("script_iteration", 1)) >= settings.max_script_iterations:
            return "script_gate"
        return "script_writer"

    return route


def after_script_gate(state: EpisodeState) -> str:
    action = _action(state)
    if action == "reject":
        return "cancelled"
    if action == "regenerate":
        return "script_writer"
    return "chronicle"


def after_media_gate(state: EpisodeState) -> str:
    action = _action(state)
    if action == "reject":
        return "cancelled"
    if action == "regenerate_visuals":
        return "animation"
    if action == "regenerate_audio":
        return "voice"
    if action == "regenerate_sound":
        return "sound_design"
    if action == "revise":
        return "script_writer"
    return "packager"


def after_final_gate(state: EpisodeState) -> str:
    action = _action(state)
    if action == "reject":
        return "cancelled"
    if action == "revise":
        return "script_writer"
    return "finalize"
