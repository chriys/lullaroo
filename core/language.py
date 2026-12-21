"""The language a series is written and voiced in.

A series picks its language once (English or French).  Every agent writing
for that series receives a language directive with its system prompt, and
narration uses voices that speak it.  The directive travels through a
context variable, so an agent never has to thread the language through by
hand: the graph sets it for each node, and routes set it around their calls.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Literal

LanguageId = Literal["en", "fr"]
LANGUAGE_IDS: tuple[str, ...] = ("en", "fr")
DEFAULT_LANGUAGE: LanguageId = "en"


@dataclass(frozen=True)
class Language:
    id: str
    label: str
    english_name: str
    google_locale: str
    directive: str = ""


LANGUAGES: dict[str, Language] = {
    "en": Language("en", "English", "English", "en-US"),
    "fr": Language(
        "fr",
        "Français",
        "French",
        "fr-FR",
        directive=(
            "LANGUAGE — This series is written and performed in French. Write every piece "
            "of story text in natural, contemporary French from France: titles, loglines, "
            "premises, outlines, scene descriptions, narration, dialogue, character "
            "descriptions, notes and summaries. Dialogue must sound like real spoken "
            "French (contractions, natural register, tu/vous chosen by relationship), never "
            "translated English. Keep in English only what the format fixes: JSON keys, "
            "enum values, ids, speaker labels in capitals (NARRATOR and character names as "
            "given), and audio performance tags in square brackets such as [whispers]."
        ),
    ),
}

_story_language: ContextVar[str] = ContextVar("story_language", default=DEFAULT_LANGUAGE)


def normalize_language(value: str | None) -> str:
    value = (value or "").strip().lower()[:2]
    return value if value in LANGUAGES else DEFAULT_LANGUAGE


def language(value: str | None = None) -> Language:
    return LANGUAGES[normalize_language(value if value is not None else current_language())]


def current_language() -> str:
    return _story_language.get()


class language_scope:  # noqa: N801 - used like a function
    """Write every LLM call inside this context in ``value``.

    Works with both ``with`` and ``async with``, so routes can combine it
    with their async runtime context in one statement.
    """

    def __init__(self, value: str | None) -> None:
        self._value = normalize_language(value)
        self._token: Any = None

    def __enter__(self) -> None:
        self._token = _story_language.set(self._value)

    def __exit__(self, *_exc: object) -> None:
        _story_language.reset(self._token)

    async def __aenter__(self) -> None:
        self.__enter__()

    async def __aexit__(self, *exc: object) -> None:
        self.__exit__(*exc)


def with_language_directive(system: str) -> str:
    directive = language().directive
    return f"{system}\n\n{directive}" if directive else system


def public_languages() -> list[dict[str, str]]:
    return [{"id": item.id, "label": item.label} for item in LANGUAGES.values()]
