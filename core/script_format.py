"""One layout for scripts: ``SPEAKER: words`` on a single line.

Writers (people and models) also use the screenplay layout, where the name
stands alone above the speech, bold labels, or ``MARA (whispering): …``.
Everything that reads a script goes through ``one_line_speeches`` first, so a
name is never mistaken for words to say.
"""

from __future__ import annotations

import re

UPPER = "A-ZÀ-ÖØ-Þ"
_LABEL = re.compile(
    rf"^\*{{0,2}}([{UPPER}][{UPPER}0-9 .'’\-]{{1,34}}?)\s*"  # NAME, maybe bold
    r"(\([^()]{0,120}\))?\s*(?:\*{1,2}\s*:|:\s*\*{1,2}|:)\s*(.*)$"  # (note) and colon
)
_CUE = re.compile(r"^\**SFX\s*:\s*(.+?)\**$", re.IGNORECASE)


def one_line_speeches(script: str) -> str:
    """The same script with every speech written as ``SPEAKER: (note) words``.

    A name on its own line speaks the lines below it, up to the next blank
    line.  Scripts already written on single lines come back unchanged.
    """
    result: list[str] = []
    speaker = ""  # a name given on its own line, still speaking
    started = False
    for raw in script.splitlines():
        line = raw.strip()
        cue = _CUE.match(line)
        if cue:
            result.append(f"(SFX: {cue.group(1)})")
            continue
        label = _LABEL.match(line)
        if label:
            name, note, words = label.group(1).strip(), label.group(2) or "", label.group(3)
            name = name.replace("’", "'")
            words = words.strip()
            if words:
                speaker = ""
                result.append(" ".join(filter(None, [f"{name}:", note, words])))
            else:
                speaker, started = name, False
                if note:
                    result.append(note)
            continue
        if not line:
            if started:
                speaker = ""
            result.append(raw)
            continue
        if line.startswith(("#", "[")) or set(line) <= {"-", "*", "_", "="}:
            speaker = ""
            result.append(raw)
            continue
        if speaker and not (line.startswith("(") and line.endswith(")")):
            started = True
            result.append(f"{speaker}: {line}")
            continue
        result.append(raw)
    return "\n".join(result)
