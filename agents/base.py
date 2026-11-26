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


def series_block(series: SeriesBible) -> str:
    return dump(series.model_dump())


def characters_block(characters: CharacterBible) -> str:
    return dump(characters.model_dump())


def brief_block(brief: EpisodeBrief) -> str:
    return dump(brief.model_dump())


def history_block(history: list[dict[str, Any]]) -> str:
    if not history:
        return "No previous episodes have shipped. This is the opening episode."
    return dump(history)
