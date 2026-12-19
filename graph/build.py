"""Assemble and compile the production graph."""

from __future__ import annotations

from functools import partial
from typing import Any

from langgraph.graph import END, START, StateGraph

from core.language import language_scope
from graph import nodes
from graph.routing import (
    after_final_gate,
    after_media_gate,
    after_outline,
    after_outline_gate,
    after_quality,
    after_script_gate,
)
from graph.runtime import Runtime
from graph.state import EpisodeState


def build_graph(runtime: Runtime, checkpointer: Any = None):
    """Compile the production line.

    The graph is deterministic except for the two quality loops and the four
    human gates.  Every node records a ``stage`` and appends to ``logs`` so the
    UI can reconstruct exactly what the room is doing.
    """
    settings = runtime.settings
    builder = StateGraph(EpisodeState)

    def node(fn):
        bound = partial(fn, rt=runtime)

        async def run(state: EpisodeState) -> Any:
            # Every agent in this node writes in the series' language.
            with language_scope((state.get("series_bible") or {}).get("language")):
                return await bound(state)

        run.__name__ = fn.__name__
        return run

    builder.add_node("prepare", node(nodes.prepare))
    builder.add_node("architect", node(nodes.architect))
    builder.add_node("plotter", node(nodes.plotter))
    builder.add_node("outline_critic", node(nodes.critic_outline))
    builder.add_node("outline_gate", node(nodes.outline_gate))
    builder.add_node("character_bible", node(nodes.character_bible))
    builder.add_node("script_writer", node(nodes.writer))
    builder.add_node("continuity", node(nodes.continuity))
    builder.add_node("engagement", node(nodes.engagement))
    builder.add_node("quality_critic", node(nodes.quality))
    builder.add_node("script_gate", node(nodes.script_gate))
    builder.add_node("chronicle", node(nodes.chronicle))
    builder.add_node("pronounce", node(nodes.pronounce))
    builder.add_node("voice", node(nodes.voice))
    builder.add_node("production", node(nodes.production))
    builder.add_node("sound_design", node(nodes.sound_design))
    builder.add_node("animation", node(nodes.animation))
    builder.add_node("media_gate", node(nodes.media_gate))
    builder.add_node("packager", node(nodes.packager))
    builder.add_node("final_gate", node(nodes.final_gate))
    builder.add_node("finalize", node(nodes.finalize))
    builder.add_node("cancelled", node(nodes.cancelled))

    builder.add_edge(START, "prepare")
    builder.add_edge("prepare", "architect")
    builder.add_edge("architect", "plotter")
    builder.add_edge("plotter", "outline_critic")
    builder.add_conditional_edges(
        "outline_critic",
        after_outline(settings),
        {"plotter": "plotter", "outline_gate": "outline_gate"},
    )
    builder.add_conditional_edges(
        "outline_gate",
        after_outline_gate,
        {
            "character_bible": "character_bible",
            "plotter": "plotter",
            "cancelled": "cancelled",
        },
    )
    builder.add_edge("character_bible", "script_writer")
    builder.add_edge("script_writer", "continuity")
    builder.add_edge("continuity", "engagement")
    builder.add_edge("engagement", "quality_critic")
    builder.add_conditional_edges(
        "quality_critic",
        after_quality(settings),
        {"script_writer": "script_writer", "script_gate": "script_gate"},
    )
    builder.add_conditional_edges(
        "script_gate",
        after_script_gate,
        {
            "chronicle": "chronicle",
            "script_writer": "script_writer",
            "cancelled": "cancelled",
        },
    )
    builder.add_edge("chronicle", "pronounce")
    builder.add_edge("pronounce", "voice")
    builder.add_edge("voice", "production")
    builder.add_edge("production", "sound_design")
    builder.add_edge("sound_design", "animation")
    builder.add_edge("animation", "media_gate")
    builder.add_conditional_edges(
        "media_gate",
        after_media_gate,
        {
            "packager": "packager",
            "animation": "animation",
            "voice": "voice",
            "sound_design": "sound_design",
            "script_writer": "script_writer",
            "cancelled": "cancelled",
        },
    )
    builder.add_edge("packager", "final_gate")
    builder.add_conditional_edges(
        "final_gate",
        after_final_gate,
        {
            "finalize": "finalize",
            "script_writer": "script_writer",
            "cancelled": "cancelled",
        },
    )
    builder.add_edge("finalize", END)
    builder.add_edge("cancelled", END)

    return builder.compile(checkpointer=checkpointer)
