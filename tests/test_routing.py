"""Conditional-edge behaviour: loops and gates must route deterministically."""

from __future__ import annotations

from core.config import Settings
from graph.routing import (
    after_final_gate,
    after_media_gate,
    after_outline,
    after_outline_gate,
    after_quality,
    after_script_gate,
)


def settings(**overrides) -> Settings:
    base = {
        "outline_score_threshold": 8.0,
        "max_outline_iterations": 3,
        "max_script_iterations": 3,
    }
    base.update(overrides)
    return Settings(**base)


def test_outline_clears_bar() -> None:
    route = after_outline(settings())
    state = {
        "outline_review": {"scores": [{"overall": 8.4}, {"overall": 7.1}]},
        "outline_iteration": 1,
    }
    assert route(state) == "outline_gate"


def test_outline_loops_when_below_bar() -> None:
    route = after_outline(settings())
    state = {
        "outline_review": {"scores": [{"overall": 6.0}, {"overall": 7.9}]},
        "outline_iteration": 1,
    }
    assert route(state) == "plotter"


def test_outline_stops_at_iteration_cap() -> None:
    route = after_outline(settings(max_outline_iterations=2))
    state = {"outline_review": {"scores": [{"overall": 1.0}]}, "outline_iteration": 2}
    assert route(state) == "outline_gate"


def test_outline_empty_review_is_not_approved() -> None:
    route = after_outline(settings())
    assert route({"outline_iteration": 1}) == "plotter"


def test_outline_gate_actions() -> None:
    assert after_outline_gate({"gate_decision": "approve"}) == "character_bible"
    assert after_outline_gate({"gate_decision": "edit"}) == "character_bible"
    assert after_outline_gate({"gate_decision": "regenerate"}) == "plotter"
    assert after_outline_gate({"gate_decision": "reject"}) == "cancelled"
    # Default when no decision is recorded is a safe approval.
    assert after_outline_gate({}) == "character_bible"


def test_quality_loop_and_cap() -> None:
    route = after_quality(settings(max_script_iterations=3))
    passing = {"qc_report": {"passed": True}, "script_iteration": 1}
    failing = {"qc_report": {"passed": False}, "script_iteration": 1}
    at_cap = {"qc_report": {"passed": False}, "script_iteration": 3}
    assert route(passing) == "script_gate"
    assert route(failing) == "script_writer"
    assert route(at_cap) == "script_gate"


def test_script_gate_actions() -> None:
    assert after_script_gate({"gate_decision": "approve"}) == "chronicle"
    assert after_script_gate({"gate_decision": "edit"}) == "chronicle"
    assert after_script_gate({"gate_decision": "regenerate"}) == "script_writer"
    assert after_script_gate({"gate_decision": "reject"}) == "cancelled"


def test_media_gate_actions() -> None:
    assert after_media_gate({"gate_decision": "approve"}) == "packager"
    assert after_media_gate({"gate_decision": "regenerate_visuals"}) == "animation"
    assert after_media_gate({"gate_decision": "regenerate_audio"}) == "voice"
    assert after_media_gate({"gate_decision": "regenerate_sound"}) == "sound_design"
    assert after_media_gate({"gate_decision": "revise"}) == "script_writer"
    assert after_media_gate({"gate_decision": "reject"}) == "cancelled"


def test_final_gate_actions() -> None:
    assert after_final_gate({"gate_decision": "approve"}) == "finalize"
    assert after_final_gate({"gate_decision": "revise"}) == "script_writer"
    assert after_final_gate({"gate_decision": "reject"}) == "cancelled"
