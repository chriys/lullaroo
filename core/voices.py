"""Narration providers, cinematic voice catalogue, and performance direction.

Two providers are supported:

* **ElevenLabs** — expressive studio voices; ``eleven_v3`` accepts inline audio
  tags such as ``[whispers]`` so a scene direction becomes a real performance.
* **Google Cloud Chirp 3 HD** — 30 high-definition voices; emotion is shaped
  through speaking rate and volume gain.  Chirp 3 HD rejects the ``pitch``
  parameter outright (HTTP 400), so it is deliberately never sent.

The character bible stores a *provider-neutral archetype* (``smoky-female``,
``deep-male``…).  The episode brief stores the provider and the director's
explicit voice picks, so the same cast can move between vendors without losing
its casting intent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from core.config import Settings
from core.language import language as language_for
from memory.models import NARRATION_STYLE_IDS, TTS_PROVIDERS, VOICE_ARCHETYPES

PROVIDER_IDS: tuple[str, ...] = TTS_PROVIDERS
DEFAULT_PROVIDER = "elevenlabs"

# Old OpenAI voice names appear in persisted bibles from earlier runs.  Map them
# onto archetypes so existing series keep a sensible cast.
LEGACY_VOICE_MAP = {
    "alloy": "neutral",
    "echo": "warm-male",
    "fable": "crisp-male",
    "onyx": "deep-male",
    "nova": "bright-female",
    "shimmer": "smoky-female",
}


@dataclass(frozen=True)
class Voice:
    id: str
    name: str
    descriptor: str
    archetypes: tuple[str, ...] = ()
    best_for: str = "character"
    locale: str = "en-US"

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "descriptor": self.descriptor,
            "label": f"{self.name} · {self.descriptor}",
            "archetypes": list(self.archetypes),
            "best_for": self.best_for,
            "locale": self.locale,
        }


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    short_label: str
    description: str
    env_var: str
    docs_url: str
    default_voice: str
    voices: tuple[Voice, ...]
    fallback_model: str | None = None


ELEVENLABS_VOICES: tuple[Voice, ...] = (
    Voice(
        "JBFqnCBsd6RMkjVDRZzb",
        "George",
        "Warm British gravitas; wounded authority",
        ("crisp-male", "warm-male"),
        "both",
    ),
    Voice(
        "21m00Tcm4TlvDq8ikWAM",
        "Rachel",
        "Close-mic American; composed, cinematic narrator",
        ("neutral", "warm-female"),
        "both",
    ),
    Voice(
        "pNInz6obpgDQGcFmaJgB",
        "Adam",
        "Deep, grounded American baritone",
        ("deep-male",),
        "both",
    ),
    Voice(
        "nPczCjzI2devNBz1zQrb",
        "Brian",
        "Resonant movie-trailer depth",
        ("deep-male",),
        "both",
    ),
    Voice(
        "XB0fDUnXU5powFXDhCwa",
        "Charlotte",
        "Smoky, intimate screen-siren",
        ("smoky-female",),
    ),
    Voice(
        "EXAVITQu4vr4xnSDxMaL",
        "Bella",
        "Soft, vulnerable intimacy",
        ("youthful-female", "warm-female"),
    ),
    Voice(
        "ErXwobaYiN019PkySvjV",
        "Antoni",
        "Warm, magnetic leading man",
        ("warm-male",),
    ),
    Voice(
        "onwK4e9ZLuTAKqWW03F9",
        "Daniel",
        "Crisp British control; quiet menace",
        ("crisp-male",),
    ),
    Voice(
        "pFZP5JQG7iQjIQuC4Bku",
        "Lily",
        "Warm British naturalism; quick wit",
        ("warm-female", "bright-female"),
    ),
    Voice(
        "yoZ06aMxZJJ28mfd3POQ",
        "Sam",
        "Raspy, raw-edged; unpredictable",
        ("gravel-male", "youthful-male"),
    ),
    Voice(
        "N2lVS1w4EtoT3dr4eOWO",
        "Callum",
        "Intense, whispered danger",
        ("gravel-male", "deep-male"),
    ),
    Voice(
        "LcfcDJNUP1GQjkzn1xUU",
        "Emily",
        "Calm, expressive emotional precision",
        ("warm-female",),
    ),
    Voice(
        "cgSgspJ2msm6clMCkdW9",
        "Jessica",
        "Bright, playful, mercurial",
        ("bright-female", "youthful-female"),
    ),
    Voice(
        "Xb7hH8MSUJpSbSDYk0k2",
        "Alice",
        "Confident British cool; spy-thriller",
        ("smoky-female", "neutral"),
    ),
    Voice(
        "piTKgcLEGmPE4e6mEKli",
        "Nicole",
        "Whispered, conspiratorial",
        ("smoky-female",),
    ),
    Voice(
        "t0jbNlBVZ17f02VDIeMI",
        "Jessie",
        "Raspy, streetwise, hurt",
        ("gravel-female",),
    ),
    Voice(
        "AZnzlk1XvdvUeBnXmlld",
        "Domi",
        "Strong, defiant, driving",
        ("bright-female", "gravel-female"),
    ),
    Voice(
        "VR6AewLTigWG4xSOukaG",
        "Arnold",
        "Crisp, clinical authority",
        ("crisp-male",),
    ),
    Voice(
        "TxGEqnHWrfWFTfGW9XjX",
        "Josh",
        "Young, deep, searching",
        ("youthful-male",),
    ),
    Voice(
        "SAz9YHcvj6GT2YYXdXww",
        "River",
        "Neutral, grounded, androgynous",
        ("neutral",),
        "both",
    ),
)

GOOGLE_VOICES: tuple[Voice, ...] = (
    Voice("en-US-Chirp3-HD-Charon", "Charon", "Steady, informative; classic narrator", ("deep-male",), "both"),
    Voice("en-US-Chirp3-HD-Alnilam", "Alnilam", "Firm, authoritative", ("deep-male",), "both"),
    Voice("en-US-Chirp3-HD-Orus", "Orus", "Firm, commanding", ("deep-male",)),
    Voice("en-US-Chirp3-HD-Achird", "Achird", "Friendly, disarming", ("warm-male",)),
    Voice("en-US-Chirp3-HD-Puck", "Puck", "Upbeat, mischievous", ("warm-male", "youthful-male")),
    Voice("en-US-Chirp3-HD-Umbriel", "Umbriel", "Easy-going, wry", ("warm-male",)),
    Voice("en-US-Chirp3-HD-Zubenelgenubi", "Zubenelgenubi", "Casual, natural", ("youthful-male",)),
    Voice("en-US-Chirp3-HD-Algenib", "Algenib", "Gravelly, weathered", ("gravel-male",)),
    Voice("en-US-Chirp3-HD-Fenrir", "Fenrir", "Excitable, volatile", ("gravel-male", "youthful-male")),
    Voice("en-US-Chirp3-HD-Algieba", "Algieba", "Smooth, confident", ("crisp-male",)),
    Voice("en-US-Chirp3-HD-Iapetus", "Iapetus", "Clear, assured", ("crisp-male",)),
    Voice("en-US-Chirp3-HD-Rasalgethi", "Rasalgethi", "Informative, precise", ("crisp-male",)),
    Voice("en-US-Chirp3-HD-Sadaltager", "Sadaltager", "Knowledgeable, measured", ("crisp-male",)),
    Voice("en-US-Chirp3-HD-Achernar", "Achernar", "Soft, intimate", ("warm-female",)),
    Voice("en-US-Chirp3-HD-Callirrhoe", "Callirrhoe", "Easy-going, warm", ("warm-female",)),
    Voice("en-US-Chirp3-HD-Sulafat", "Sulafat", "Warm, generous", ("warm-female",)),
    Voice("en-US-Chirp3-HD-Vindemiatrix", "Vindemiatrix", "Gentle, tender", ("warm-female",)),
    Voice("en-US-Chirp3-HD-Aoede", "Aoede", "Breezy, luminous", ("bright-female",), "both"),
    Voice("en-US-Chirp3-HD-Autonoe", "Autonoe", "Bright, quick", ("bright-female",)),
    Voice("en-US-Chirp3-HD-Laomedeia", "Laomedeia", "Upbeat, playful", ("bright-female",)),
    Voice("en-US-Chirp3-HD-Sadachbia", "Sadachbia", "Lively, mischievous", ("youthful-male",)),
    Voice("en-US-Chirp3-HD-Zephyr", "Zephyr", "Bright, ethereal", ("bright-female",), "both"),
    Voice("en-US-Chirp3-HD-Despina", "Despina", "Smooth, intimate", ("smoky-female",)),
    Voice("en-US-Chirp3-HD-Kore", "Kore", "Firm, magnetic", ("smoky-female",)),
    Voice("en-US-Chirp3-HD-Pulcherrima", "Pulcherrima", "Forward, bold", ("smoky-female",)),
    Voice("en-US-Chirp3-HD-Enceladus", "Enceladus", "Breathy, vulnerable", ("youthful-male",)),
    Voice("en-US-Chirp3-HD-Erinome", "Erinome", "Clear, youthful", ("youthful-female",)),
    Voice("en-US-Chirp3-HD-Leda", "Leda", "Youthful, bright", ("youthful-female",)),
    Voice("en-US-Chirp3-HD-Gacrux", "Gacrux", "Mature, lived-in", ("gravel-female",)),
    Voice("en-US-Chirp3-HD-Schedar", "Schedar", "Even, grounded", ("neutral",), "both"),
)

PROVIDERS: dict[str, Provider] = {
    "elevenlabs": Provider(
        id="elevenlabs",
        label="ElevenLabs",
        short_label="ElevenLabs",
        description=(
            "Studio-grade character acting with inline performance tags: whispers, "
            "laughs, sighs and shifts in intensity land on the line."
        ),
        env_var="ELEVENLABS_API_KEY",
        docs_url="https://elevenlabs.io/docs/api-reference/text-to-speech/convert",
        default_voice="JBFqnCBsd6RMkjVDRZzb",  # George
        voices=ELEVENLABS_VOICES,
        fallback_model="eleven_multilingual_v2",
    ),
    "google_chirp3": Provider(
        id="google_chirp3",
        label="Google Cloud · Chirp 3 HD",
        short_label="Chirp 3 HD",
        description=(
            "Thirty high-definition voices with fine rate and gain control. "
            "Directions are translated into a physical performance."
        ),
        env_var="GOOGLE_TTS_API_KEY",
        docs_url="https://cloud.google.com/text-to-speech/docs/chirp3-hd",
        default_voice="en-US-Chirp3-HD-Charon",
        voices=GOOGLE_VOICES,
    ),
}


# ------------------------------------------------------------------ provider
def normalize_provider(value: str | None, fallback: str = DEFAULT_PROVIDER) -> str:
    candidate = (value or "").strip().lower()
    if candidate in PROVIDERS:
        return candidate
    fallback = (fallback or DEFAULT_PROVIDER).strip().lower()
    return fallback if fallback in PROVIDERS else DEFAULT_PROVIDER


def provider_spec(provider: str | None, fallback: str = DEFAULT_PROVIDER) -> Provider:
    return PROVIDERS[normalize_provider(provider, fallback)]


def provider_label(provider: str | None, fallback: str = DEFAULT_PROVIDER) -> str:
    return provider_spec(provider, fallback).label


def provider_short_label(provider: str | None, fallback: str = DEFAULT_PROVIDER) -> str:
    return provider_spec(provider, fallback).short_label


def provider_env(provider: str | None, fallback: str = DEFAULT_PROVIDER) -> str:
    return provider_spec(provider, fallback).env_var


def provider_model(provider: str | None, settings: Settings | None = None) -> str:
    spec = provider_spec(provider, getattr(settings, "tts_provider", DEFAULT_PROVIDER))
    if spec.id == "elevenlabs":
        return (settings.elevenlabs_model if settings else "") or "eleven_v3"
    return "Chirp 3 HD"


def provider_voice_ids(provider: str | None, fallback: str = DEFAULT_PROVIDER) -> tuple[str, ...]:
    return tuple(voice.id for voice in provider_spec(provider, fallback).voices)


def provider_voices(provider: str | None, fallback: str = DEFAULT_PROVIDER) -> tuple[Voice, ...]:
    return provider_spec(provider, fallback).voices


def voice_meta(provider: str | None, voice_id: str) -> Voice | None:
    for voice in provider_voices(provider):
        if voice.id == voice_id:
            return voice
    return None


def is_valid_voice(provider: str | None, voice_id: str | None) -> bool:
    return bool(voice_id) and voice_id in provider_voice_ids(provider)


def voice_label(provider: str | None, voice_id: str) -> str:
    voice = voice_meta(provider, voice_id)
    return f"{voice.name} · {voice.descriptor}" if voice else voice_id


def voice_name(provider: str | None, voice_id: str) -> str:
    voice = voice_meta(provider, voice_id)
    return voice.name if voice else voice_id


# --------------------------------------------------------------------- cast
def archetype_for(value: str | None) -> str:
    cleaned = (value or "").strip().lower()
    if cleaned in VOICE_ARCHETYPES:
        return cleaned
    if cleaned in LEGACY_VOICE_MAP:
        return LEGACY_VOICE_MAP[cleaned]
    return "neutral"


def _pick_voice(provider: str, archetype: str, avoid: set[str]) -> str:
    spec = provider_spec(provider)
    matches = [voice for voice in spec.voices if archetype in voice.archetypes]
    candidates = matches or list(spec.voices)
    for candidate in candidates:
        if candidate.id not in avoid:
            return candidate.id
    return candidates[0].id if candidates else spec.default_voice


def default_narrator_voice(provider: str | None, fallback: str = DEFAULT_PROVIDER) -> str:
    return provider_spec(provider, fallback).default_voice


def narrator_voice(provider: str | None, requested: str | None = None) -> str:
    if is_valid_voice(provider, requested):
        return str(requested)
    # A saved archetype can also be an explicit narrator request.
    cleaned = (requested or "").strip().lower()
    if cleaned in VOICE_ARCHETYPES and requested:
        return _pick_voice(normalize_provider(provider), cleaned, set())
    return default_narrator_voice(provider)


def resolve_character_voice(provider: str | None, requested: str | None, *, avoid: set[str] | None = None) -> str:
    if is_valid_voice(provider, requested):
        return str(requested)
    archetype = archetype_for(requested)
    avoid = set(avoid or ())
    avoid.add(default_narrator_voice(provider))
    return _pick_voice(normalize_provider(provider), archetype, avoid)


def resolve_cast(
    provider: str | None,
    characters: list[Any],
    overrides: dict[str, str] | None = None,
    *,
    single_narrator: bool = False,
) -> dict[str, str]:
    """Name/id → provider voice id, honouring the director's explicit picks.

    In single-narrator mode every role resolves to the narrator voice; the
    speaker labels survive so the performance can shift register per character.
    """
    spec = provider_spec(provider)
    raw = {
        str(key).strip(): str(value).strip()
        for key, value in (overrides or {}).items()
        if str(value or "").strip()
    }
    narrator = narrator_voice(spec.id, raw.get("NARRATOR") or raw.get("narrator"))
    if single_narrator:
        shared: dict[str, str] = {"NARRATOR": narrator}
        for character in characters:
            name = str(getattr(character, "name", "") or "").strip()
            character_id = str(getattr(character, "id", "") or "").strip()
            if name:
                shared[name.upper()] = narrator
            if character_id:
                shared[character_id] = narrator
        for key in raw:
            upper = key.upper()
            if upper != "NARRATOR" and upper not in shared and key not in shared:
                shared[upper] = narrator
        return shared
    mapping: dict[str, str] = {"NARRATOR": narrator}
    used = {narrator}
    for character in characters:
        name = str(getattr(character, "name", "") or "").strip()
        character_id = str(getattr(character, "id", "") or "").strip()
        requested = (
            raw.get(name.upper())
            or raw.get(character_id)
            or raw.get(character_id.upper())
            or raw.get(name)
            or getattr(character, "voice", "")
        )
        voice = resolve_character_voice(spec.id, requested, avoid=used)
        if name:
            mapping[name.upper()] = voice
        if character_id:
            mapping[character_id] = voice
        used.add(voice)
    for key, value in raw.items():
        upper = key.upper()
        if upper == "NARRATOR" or key in mapping or upper in mapping:
            continue
        if value in provider_voice_ids(spec.id):
            mapping[upper] = value
    return mapping


def cast_public(provider: str, cast: dict[str, str]) -> dict[str, str]:
    """Human-readable cast, for the episode summary."""
    return {speaker: voice_label(provider, voice) for speaker, voice in cast.items()}


# -------------------------------------------------------------- performance
EMOTIONS = (
    "furious",
    "fearful",
    "sorrowful",
    "urgent",
    "whispered",
    "amused",
    "tender",
    "wistful",
    "commanding",
    "neutral",
)

_EMOTION_CUES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "furious",
        (
            "furious",
            "fury",
            "rage",
            "angry",
            "anger",
            "snap",
            "snarl",
            "venom",
            "bitter",
            "clipped",
            "ice",
            "savage",
        ),
    ),
    (
        "fearful",
        (
            "afraid",
            "fear",
            "terrified",
            "panic",
            "trembl",
            "nervous",
            "anxious",
            "shaky",
            "horrified",
        ),
    ),
    (
        "sorrowful",
        ("grief", "griev", "sad", "cry", "tear", "mourn", "sorrow", "loss", "hollow"),
    ),
    (
        "urgent",
        ("urgent", "desperate", "breathless", "hurry", "rush", "frantic", "alarm", "run"),
    ),
    (
        "whispered",
        ("whisper", "hush", "barely audible", "under her breath", "under his breath", "murmur"),
    ),
    (
        "amused",
        ("amused", "wry", "laugh", "tease", "playful", "joke", "sardonic", "smile", "grin"),
    ),
    (
        "tender",
        ("tender", "soft", "gentle", "intimate", "love", "warm", "close", "protective"),
    ),
    (
        "wistful",
        ("wistful", "longing", "yearn", "remember", "memory", "faraway", "nostalg"),
    ),
    (
        "commanding",
        ("command", "authority", "firm", "demand", "threat", "controlled", "measured", "order"),
    ),
)


def _first_cue(blob: str) -> tuple[int, str] | None:
    matches: list[tuple[int, str]] = []
    for emotion, cues in _EMOTION_CUES:
        positions = [blob.find(cue) for cue in cues]
        found = [position for position in positions if position >= 0]
        if found:
            matches.append((min(found), emotion))
    return min(matches) if matches else None


def emotion_for(direction: str, text: str = "") -> str:
    """Turn a director's note into one of the performance emotions.

    The earliest emotional cue wins, so "whispered, afraid" is a whisper rather
    than a generic fear read.
    """
    match = _first_cue((direction or "").lower())
    if match:
        return match[1]
    match = _first_cue((text or "")[:200].lower())
    return match[1] if match else "neutral"


# Only tags that colour the voice without inserting sounds (a [chuckles] or
# [sighs] tag adds a noise mid-sentence, heard as a hiccup in the narration).
_ELEVENLABS_TAGS = {
    "sorrowful": "[sad]",
    "whispered": "[whispers]",
}

_ELEVENLABS_SETTINGS = {
    # stability / style.  A narration must keep one steady, natural tone: low
    # stability makes the pace and timbre drift (heard as slow-downs and odd
    # breaks), so emotion moves the settings only a little.
    "neutral": (0.55, 0.35),
    "tender": (0.55, 0.38),
    "wistful": (0.55, 0.38),
    "amused": (0.5, 0.42),
    "urgent": (0.5, 0.42),
    "fearful": (0.5, 0.42),
    "furious": (0.5, 0.45),
    "sorrowful": (0.55, 0.4),
    "whispered": (0.6, 0.3),
    "commanding": (0.52, 0.42),
}


# ------------------------------------------------------------ narration style
@dataclass(frozen=True)
class NarrationStyle:
    """How the single narrator performs an episode.

    ``direction`` steers the voice director's notes; the numbers shape the
    provider request so the difference is audible, not only written down.
    """

    id: str
    label: str
    description: str
    direction: str
    speed: float  # multiplier on TTS_SPEED (ElevenLabs speed, Google speakingRate)
    stability_shift: float  # added to ElevenLabs stability (lower = more volatile)
    style_shift: float  # added to ElevenLabs style exaggeration
    volume_db: float  # added to Google volumeGainDb
    pause_scale: float  # multiplier on the pauses between segments

    def public(self) -> dict[str, str]:
        return {"id": self.id, "label": self.label, "description": self.description}


NARRATION_STYLES: dict[str, NarrationStyle] = {
    "documentary": NarrationStyle(
        id="documentary",
        label="Documentary",
        description="Measured and observational. One steady voice reports the story.",
        direction=(
            "DOCUMENTARY STYLE: measured, observational, composed. Keep character shifts "
            "subtle — a slight change of register and pace, never a performance. Emotion is "
            "reported more than acted; let the words carry the drama."
        ),
        speed=1.0,
        stability_shift=0.0,
        style_shift=0.0,
        volume_db=0.0,
        pause_scale=1.0,
    ),
    "theatrical": NarrationStyle(
        id="theatrical",
        label="Theatrical",
        description="Big character shifts and dramatic pauses. One actor plays the whole cast.",
        direction=(
            "THEATRICAL STYLE: one actor playing the whole cast on stage. Make each character "
            "distinct through bold register, rhythm and attitude. Lean into the emotion of every "
            "line, build tension toward the big beats and land them after a held pause."
        ),
        speed=0.97,
        stability_shift=-0.12,
        style_shift=0.15,
        volume_db=1.5,
        pause_scale=1.35,
    ),
    "intimate": NarrationStyle(
        id="intimate",
        label="Intimate",
        description="Close and hushed, as if told to one listener in the dark.",
        direction=(
            "INTIMATE STYLE: close-mic, hushed, confiding — told to one listener in the dark. "
            "Keep the volume low and the pace unhurried; favour tender, wistful and whispered "
            "directions. Character shifts stay gentle; tension comes from restraint, never volume."
        ),
        speed=0.92,
        stability_shift=0.08,
        style_shift=-0.1,
        volume_db=-3.0,
        pause_scale=1.15,
    ),
}
DEFAULT_NARRATION_STYLE = "documentary"
assert tuple(NARRATION_STYLES) == NARRATION_STYLE_IDS


def narration_style(style_id: str | None) -> NarrationStyle:
    return NARRATION_STYLES.get(style_id or "", NARRATION_STYLES[DEFAULT_NARRATION_STYLE])


def _clamp(value: float, low: float, high: float) -> float:
    return round(max(low, min(high, value)), 3)


def elevenlabs_performance(emotion: str, style_id: str | None = None) -> dict[str, Any]:
    stability, style = _ELEVENLABS_SETTINGS.get(emotion, _ELEVENLABS_SETTINGS["neutral"])
    narration = narration_style(style_id)
    return {
        "stability": _clamp(stability + narration.stability_shift, 0.0, 1.0),
        "similarity_boost": 0.8,
        "style": _clamp(style + narration.style_shift, 0.0, 1.0),
        "use_speaker_boost": True,
    }


def elevenlabs_speed(speed: float, style_id: str | None = None) -> float:
    # ElevenLabs accepts 0.7–1.2.
    return _clamp(speed * narration_style(style_id).speed, 0.7, 1.2)


def elevenlabs_script(text: str, emotion: str, model: str) -> str:
    """Add an inline acting tag when the selected model can perform it."""
    if "v3" not in (model or "").lower():
        return text
    tag = _ELEVENLABS_TAGS.get(emotion)
    if tag and not text.lstrip().startswith("["):
        return f"{tag} {text}"
    return text


_GOOGLE_PERFORMANCE = {
    # rate multiplier, volume gain (dB).  Chirp 3 HD has no pitch control:
    # sending any non-zero ``pitch`` fails with INVALID_ARGUMENT, so the
    # request carries rate and gain only.
    # Kept within a few percent: bigger rate swings sound like the narration
    # slowing down and speeding up.
    "neutral": (1.0, 0.0),
    "tender": (0.97, -1.0),
    "wistful": (0.96, -1.0),
    "amused": (1.02, 0.5),
    "urgent": (1.05, 1.0),
    "fearful": (1.04, 0.5),
    "furious": (1.04, 1.5),
    "sorrowful": (0.96, -1.0),
    "whispered": (0.97, -3.0),
    "commanding": (0.99, 1.5),
}


def google_audio_config(
    emotion: str, speed: float = 1.0, style_id: str | None = None
) -> dict[str, Any]:
    rate, volume = _GOOGLE_PERFORMANCE.get(emotion, _GOOGLE_PERFORMANCE["neutral"])
    narration = narration_style(style_id)
    return {
        "audioEncoding": "MP3",
        "sampleRateHertz": 24000,
        "speakingRate": _clamp(speed * rate * narration.speed, 0.25, 4.0),
        "volumeGainDb": _clamp(volume + narration.volume_db, -96.0, 16.0),
    }


# --------------------------------------------------------------- public API
def public_tts_config(settings: Settings) -> dict[str, Any]:
    """The shape `/api/config` exposes to the casting UI."""
    providers = []
    for spec in PROVIDERS.values():
        providers.append(
            {
                "id": spec.id,
                "label": spec.label,
                "short_label": spec.short_label,
                "description": spec.description,
                "env_var": spec.env_var,
                "docs_url": spec.docs_url,
                "model": provider_model(spec.id, settings),
                "available": settings.tts_provider_available(spec.id),
                "default_voice": spec.default_voice,
                "voices": [voice.public() for voice in spec.voices],
            }
        )
    return {
        "default_provider": settings.resolved_tts_provider,
        "providers": providers,
        "default_narration_style": DEFAULT_NARRATION_STYLE,
        "narration_styles": [style.public() for style in NARRATION_STYLES.values()],
    }


_CHIRP_VOICE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}-(Chirp3-HD-[A-Za-z]+)$")


def localize_voice(provider: str, voice: str, language: str | None) -> str:
    """The same voice, speaking the series' language.

    Google's Chirp 3 HD voices exist per locale (``fr-FR-Chirp3-HD-Charon``),
    so the catalogue's English ids are moved to the language's locale.
    ElevenLabs voices are multilingual: the same id speaks French text.
    """
    if provider != "google_chirp3" or not voice:
        return voice
    match = _CHIRP_VOICE.match(voice)
    if not match:
        return voice
    return f"{language_for(language).google_locale}-{match.group(1)}"
