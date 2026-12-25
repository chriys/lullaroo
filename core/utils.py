"""Small, dependency-free helpers shared by the backend."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any


class JsonParseError(ValueError):
    """Raised when an LLM response does not contain a JSON object/array."""


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def slugify(value: str, fallback: str = "episode") -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return cleaned[:60] or fallback


def word_count(text: str) -> int:
    # Letters of any language: "élève" is one word, and so are "don't" and "l’été".
    return len(re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text))


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + " …"


def _balanced_json_slice(text: str, opener: str, closer: str) -> str | None:
    """Return the first balanced ``opener…closer`` slice, ignoring braces in strings."""
    start = text.find(opener)
    if start == -1:
        return None
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == opener:
            depth += 1
        elif char == closer:
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return None


def extract_json(text: str) -> Any:
    """Parse JSON out of a model response, tolerating markdown fences and prose."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", stripped)
        stripped = re.sub(r"\s*```\s*$", "", stripped)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        candidate = _balanced_json_slice(stripped, opener, closer)
        if candidate:
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue
    raise JsonParseError(f"Could not parse JSON from model output: {truncate(stripped, 300)!r}")


def safe_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)
