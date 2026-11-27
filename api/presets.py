"""Curated starting points for the brief composer."""

from __future__ import annotations

FORMULAS: list[dict] = [
    {
        "id": "enemies-to-lovers",
        "name": "Enemies to Lovers",
        "genre": "Romance / Suspense",
        "tagline": "Forced proximity. Sharp edges. A betrayal that lands.",
        "tone": "Dark romantic suspense",
        "tension": 5,
        "heat": 4,
        "default_goal": (
            "Escalate the forced proximity and plant the seed of betrayal, without letting "
            "either lead admit what they want."
        ),
        "threads": ["Who was on the causeway that night?", "Why did the family pay for silence?"],
    },
    {
        "id": "slow-burn-mystery",
        "name": "Slow-burn Mystery",
        "genre": "Mystery",
        "tagline": "One small lie, dissected across a season.",
        "tone": "Cold coastal noir",
        "tension": 4,
        "heat": 2,
        "default_goal": (
            "Turn an insignificant discrepancy into the crack the investigator cannot stop "
            "pressing, and make the town close ranks."
        ),
        "threads": ["The witness who changed their statement", "A key that opens nothing"],
    },
    {
        "id": "gothic-haunting",
        "name": "Gothic Haunting",
        "genre": "Gothic / Romance",
        "tagline": "A house that remembers. A love that shouldn't.",
        "tone": "Salt-bitten gothic",
        "tension": 4,
        "heat": 3,
        "default_goal": (
            "Make the house itself a witness, deepen the dependency between the leads, and "
            "end on a discovery that re-reads an earlier act of care."
        ),
        "threads": ["A room that is always cold", "The previous owner's letters"],
    },
    {
        "id": "heist-crew",
        "name": "Heist Crew",
        "genre": "Crime / Thriller",
        "tagline": "The plan is perfect. The people are not.",
        "tone": "Lean, wry thriller",
        "tension": 5,
        "heat": 1,
        "default_goal": (
            "Put the crew inside the impossible window, reveal one incompatible loyalty, and "
            "end with the take in hand and the exit gone."
        ),
        "threads": ["Who tipped the venue?", "The second key card"],
    },
    {
        "id": "second-chance",
        "name": "Second-chance Romance",
        "genre": "Romance / Drama",
        "tagline": "Ten years later, the same weather.",
        "tone": "Warm, aching contemporary",
        "tension": 3,
        "heat": 4,
        "default_goal": (
            "Force the former lovers to work one last shift together and let the unresolved "
            "thing surface sideways, through competence rather than confession."
        ),
        "threads": ["The song neither will name", "A letter that was never sent"],
    },
    {
        "id": "cosmic-odyssey",
        "name": "Cosmic Odyssey",
        "genre": "Science Fiction",
        "tagline": "A quiet ship at the edge of signal.",
        "tone": "Awe-struck sci-fi",
        "tension": 3,
        "heat": 1,
        "default_goal": (
            "Let the crew receive a transmission they were never meant to hear, split the "
            "ship on what it means, and end on the reply that is already on its way."
        ),
        "threads": ["The transmission's timestamp", "The empty cryo bay"],
    },
]

TONE_PRESETS = [
    "Dark romantic suspense",
    "Salt-bitten gothic",
    "Cold coastal noir",
    "Lean, wry thriller",
    "Warm, aching contemporary",
    "Awe-struck sci-fi",
    "Slow-burn literary drama",
]

LENGTH_OPTIONS = [10, 12, 15, 18, 20, 25]
