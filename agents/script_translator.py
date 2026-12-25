"""Translate a finished script line by line: the same script, another language.

Only the words a listener hears are translated.  Speaker labels, scene
markers, sound cues and acting notes stay where they are, so the translated
script has exactly the same lines, spoken by the same people, in the same order.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pydantic import BaseModel, Field

from agents.base import AgentContext, dump, system_for
from agents.series_translator import chunks
from agents.tts_utils import SPEAKER_RE, clean_spoken_text, parse_script_lines
from core.language import language, language_scope
from core.llm import LLMError
from core.logging import get_logger
from core.script_format import one_line_speeches
from memory.models import CharacterBible

logger = get_logger("lullaroo.script_translator")

CHUNK_CHARS = 4500
CONTEXT_LINES = 6

ROLE = "SCRIPT TRANSLATOR"
DETAIL = """You translate audio-drama scripts for the ear, line by line, as a native
dialogue adapter would.
- Translate every value into the target language, naturally and idiomatically. Keep
  the meaning, the subtext, the register and roughly the spoken length.
- Return every key you received, one translated line per key. Never merge, split,
  drop, add or explain a line.
- Never translate character names, place names or invented proper nouns.
- Stay consistent: the same people address each other the same way (tu or vous in
  French) from the first line to the last, and a recurring phrase is always
  translated the same way.
- Translate titles as a publisher would for a local release, unless the title is
  only a name.
Output only the JSON object."""

_PARENTHETICAL = re.compile(r"\([^()]{0,200}\)")


class TranslatedLines(BaseModel):
    items: dict[str, str] = Field(description="the same keys, each line translated")


@dataclass
class TranslatedScript:
    script: str
    title: str
    logline: str


@dataclass
class _Line:
    """A raw script line: ``prefix`` is kept, ``text`` (if any) is translated."""

    prefix: str
    text: str = ""


def split_script(script: str) -> list[_Line]:
    """Every raw line, with the part to translate separated from the structure."""
    result: list[_Line] = []
    for raw in one_line_speeches(script).splitlines():
        line = raw.strip()
        if line.startswith("#"):
            marks, _, heading = line.partition(" ")
            result.append(_Line(f"{marks} ", heading.strip()))
            continue
        structural = (
            not line
            or set(line) <= {"-", "*", "_", "="}
            or line.startswith("[")
            or (line.startswith("(") and line.endswith(")"))
        )
        if structural:
            result.append(_Line(raw))
            continue
        match = SPEAKER_RE.match(line)
        speaker, text = (match.group(1).strip(), match.group(2)) if match else ("NARRATOR", line)
        notes = " ".join(_PARENTHETICAL.findall(text))
        spoken = clean_spoken_text(_PARENTHETICAL.sub(" ", text))
        if not spoken:
            result.append(_Line(raw))
            continue
        result.append(_Line(f"{speaker}: {notes + ' ' if notes else ''}", spoken))
    return result


def _one_line(text: str, speaker: str) -> str:
    """A translated line, safe to put back after its speaker label."""
    text = " ".join(text.split())
    label = f"{speaker}:"
    if speaker and text.upper().startswith(label):
        text = text[len(label) :].strip()
    return _PARENTHETICAL.sub(" ", text).strip()


async def run(
    ctx: AgentContext,
    *,
    script: str,
    logline: str,
    characters: CharacterBible,
    target: str,
) -> TranslatedScript:
    """The whole script in ``target``; raises ``LLMError`` rather than leave gaps."""
    lines = split_script(script)
    items = {str(number): line.text for number, line in enumerate(lines) if line.text}
    if logline.strip():
        items["logline"] = logline.strip()
    translated: dict[str, str] = {}

    async def ask(batch: dict[str, str]) -> None:
        # The end of the previous part keeps tone and forms of address steady.
        before = [
            {"speaker": lines[int(key)].prefix.strip(), "line": value}
            for key, value in list(translated.items())[-CONTEXT_LINES:]
            if key != "logline"
        ]
        translated.update(await _translate(ctx, batch, lines, before, characters, target))

    with language_scope(target):
        for batch in chunks(items, CHUNK_CHARS):
            await ask(batch)
        missing = {key: value for key, value in items.items() if key not in translated}
        if missing:
            logger.warning("translator skipped %d line(s); asking again", len(missing))
            for batch in chunks(missing, CHUNK_CHARS):
                await ask(batch)
    still_missing = [key for key in items if key not in translated]
    if still_missing:
        raise LLMError(f"The translation left out {len(still_missing)} line(s) of the script")

    text = "\n".join(
        f"{line.prefix}{translated[str(number)]}" if line.text else line.prefix
        for number, line in enumerate(lines)
    )
    before, after = parse_script_lines(script), parse_script_lines(text)
    if [line.speaker for line in before] != [line.speaker for line in after]:
        raise LLMError("The translated script no longer matches the original line by line")
    title = next((line for line in text.splitlines() if line.startswith("# ")), "# ")[2:].strip()
    return TranslatedScript(
        script=text.rstrip() + "\n", title=title, logline=translated.get("logline", "")
    )


async def _translate(
    ctx: AgentContext,
    batch: dict[str, str],
    lines: list[_Line],
    before: list[dict[str, str]],
    characters: CharacterBible,
    target: str,
) -> dict[str, str]:
    name = language(target).english_name

    def speaker(key: str) -> str:
        prefix = "" if key == "logline" else lines[int(key)].prefix
        return prefix.split(":")[0].strip() if ":" in prefix else ""

    speakers = {key: speaker(key) or "TITLE OR SUMMARY" for key in batch}
    cast = [{"name": item.name, "role": item.role} for item in characters.characters]
    user = f"""TARGET LANGUAGE: {name}

CHARACTERS (names stay as they are)
{dump(cast)}

ALREADY TRANSLATED, JUST BEFORE THIS PART (for continuity, do not return)
{dump(before)}

WHO SAYS EACH LINE
{dump(speakers)}

LINES TO TRANSLATE INTO {name.upper()}
{dump({"items": batch})}"""
    result = await ctx.llm.generate_json(
        node="script_translator",
        system=system_for(ROLE, DETAIL),
        user=user,
        schema=TranslatedLines,
        temperature=0.3,
        max_tokens=8000,
    )
    cleaned = {
        key: _one_line(value, speaker(key)) for key, value in result.items.items() if key in batch
    }
    return {key: value for key, value in cleaned.items() if clean_spoken_text(value)}
