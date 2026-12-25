"""How an episode is told: an immersive audio novel, or audio cinema.

In the immersive style the narrator carries the episode the way a novel does.
A listener should see every scene without a single image, so the instructions
here ask for continuous description and ``narrator_share`` checks the result.
"""

from __future__ import annotations

from agents.tts_utils import parse_script_lines
from core.utils import word_count
from memory.models import EpisodeBrief

# Asked of the writer: about two thirds. Below the floor, the draft is reworked.
TARGET_SHARE = "60-70%"
MIN_SHARE = 0.5
# Of the length asked for: a rushed draft cannot be immersive.
MIN_LENGTH = 0.85

CINEMA_NARRATOR = """- The narrator is a presence, not a summary machine: use sparingly for time, weather,
  and what cannot be heard."""

IMMERSIVE_NARRATOR = f"""- NARRATOR carries the episode, like the voice of a novel read aloud: {TARGET_SHARE} of the
  spoken words. Each narration is a full paragraph of 2-5 sentences on one line, not a caption."""

IMMERSIVE_CRAFT = """STORYTELLING: IMMERSIVE AUDIO NOVEL
The listener has no image. The narrator is their eyes, from the first line to the last.
- Do not stop at setting the scene. Between the lines of dialogue, keep describing what
  happens: each gesture, look, silence, change of breath, distance between two people.
- Give the emotional weather of the moment: what the air, the light and the body feel like,
  what someone holds back. Show it through precise, physical details; never a label such as
  "she is sad", never an explanation of what a line meant.
- Never leave more than three lines of dialogue in a row without narration.
- Narration names who is about to speak, or who has just moved, so voices are never confused.
- Dialogue stays short and charged. What a character would explain, the narrator lets us see.
- Vary the sentences: long ones to slow time down, short ones when it breaks. Each paragraph
  must bring something new to see, hear, smell or fear. No repeated images, no padding.
- The narration keeps moving the story forward: description is action seen up close."""


def immersive(brief: EpisodeBrief) -> bool:
    return brief.storytelling == "immersive"


def narrator_share(script: str) -> float:
    """The narrator's part of the words a listener hears, from 0 to 1."""
    lines = parse_script_lines(script)
    total = sum(word_count(line.text) for line in lines)
    if not total:
        return 0.0
    return sum(word_count(line.text) for line in lines if line.speaker == "NARRATOR") / total


def too_thin(brief: EpisodeBrief, script: str) -> bool:
    """An immersive episode whose narrator does not carry enough of it."""
    return immersive(brief) and narrator_share(script) < MIN_SHARE
