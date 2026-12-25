"""Shared agent plumbing: context, system prompt, prompt formatting."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from core.config import Settings
from core.llm import LLMGateway
from core.utils import truncate
from memory.models import CharacterBible, EpisodeBrief, SeriesBible


@dataclass
class AgentContext:
    settings: Settings
    llm: LLMGateway

    @property
    def demo(self) -> bool:
        return self.settings.is_demo


BASE_SYSTEM = """You are a specialised agent in Lullaroo, a professional audio drama production pipeline.
Your only job is to perform your assigned role at the highest quality.
Be concise, precise, and follow the series bible and character bible strictly.
Never invent new major plot points or characters unless explicitly instructed.
Output only the requested format.

The product is audio-first: listeners cannot see anything. Clarity, voice,
sound, silence and tension carry everything. Write for the ear, not the page."""


def system_for(role: str, detail: str) -> str:
    return f"{BASE_SYSTEM}\n\nYOUR ROLE — {role}\n{detail.strip()}"


def dump(value: Any, limit: int | None = None) -> str:
    text = json.dumps(value, ensure_ascii=False, indent=2, default=str)
    return truncate(text, limit) if limit else text


STORY_RULES = """THE DIRECTOR'S OWN STORY
This series tells the story below, written by the director. It outranks every other
instruction about plot, twists, structure and cliffhangers.
- Keep its people, events, order, places, ages and ending exactly as told.
- Tell only the part this episode covers; the season arc says which part that is.
- You may bring it to life: sensory detail, gestures, thoughts and dialogue that fit what
  is told. Never add a new event, twist, secret or main character, and never soften,
  dramatise or moralise what happened.
- If the story is told as "I", NARRATOR tells it as "I" too, in that person's voice.
- If that part has no cliffhanger, end where it naturally ends, on an image or a feeling.
  Judge the ending on truth and emotion, not on surprise."""


def story_block(series: SeriesBible) -> str:
    """The director's own story with the rules that protect it; empty without one."""
    if not series.source_story.strip():
        return ""
    return f"{STORY_RULES}\n\nSTORY\n<<<\n{series.source_story.strip()}\n>>>"


def series_block(series: SeriesBible, *, with_story: bool = True) -> str:
    bible = dump(series.model_dump(exclude={"source_story"}))
    story = story_block(series) if with_story else ""
    return f"{bible}\n\n{story}" if story else bible


def characters_block(characters: CharacterBible) -> str:
    return dump(characters.model_dump())


def brief_block(brief: EpisodeBrief) -> str:
    return dump(brief.model_dump())


def history_block(history: list[dict[str, Any]]) -> str:
    if not history:
        return "No previous episodes have shipped. This is the opening episode."
    return dump(history)
