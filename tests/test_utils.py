"""Helpers that shield the pipeline from messy model output."""

from __future__ import annotations

import pytest

from core.utils import JsonParseError, extract_json, slugify, word_count


def test_extract_plain_json() -> None:
    assert extract_json('{"a": 1}') == {"a": 1}


def test_extract_fenced_json() -> None:
    text = '```json\n{"outline": {"title": "Low Water"}}\n```'
    assert extract_json(text)["outline"]["title"] == "Low Water"


def test_extract_json_from_prose_with_braces_in_strings() -> None:
    text = 'Here is the result: {"note": "a } inside a string", "ok": true} Thanks.'
    parsed = extract_json(text)
    assert parsed["note"] == "a } inside a string"
    assert parsed["ok"] is True


def test_extract_json_rejects_garbage() -> None:
    with pytest.raises(JsonParseError):
        extract_json("no json here")


def test_slugify_and_word_count() -> None:
    assert slugify("The Salt House!") == "the-salt-house"
    assert slugify("...") == "episode"
    assert word_count("Mara, don't go — not yet.") == 5
