"""HTTP and SSE surface for the studio.

Everything the Next.js frontend needs lives under ``/api``: engine status,
the episode lifecycle, artifact downloads, the two bibles, and a polling SSE
stream that turns any browser tab into a live control room.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from agents import concept_strategist, own_story, pronunciation_scout, series_translator
from agents.base import AgentContext
from api.auth import can_access, current_user, optional_user, owner_filter, require_user
from api.genres import LAST_REVIEWED, get_genre, public_genres
from api.keycheck import check_keys
from api.presets import FORMULAS, LENGTH_OPTIONS, TONE_PRESETS
from api.schemas import (
    ConceptIdeasRequest,
    CreateEpisodeRequest,
    CreateSeriesRequest,
    EditCharacterRequest,
    EpisodeVersionRequest,
    OwnStoryRequest,
    PronunciationLockRequest,
    PronunciationPreviewRequest,
    PronunciationRequest,
    PronunciationSuggestRequest,
    RerunEpisodeRequest,
    ResumeRequest,
    RollbackCharactersRequest,
    TranslateSeriesRequest,
    UpdateSeriesRequest,
    VoicePreviewRequest,
)
from api.summary import (
    artifact_url,
    build_summary,
    episode_card,
    image_url,
    series_card,
    version_payload,
)
from core.keys import UserKeys
from core.language import language, language_scope, public_languages
from core.llm import LLMError
from core.provider_errors import explain
from core.utils import now_iso, slugify
from core.voices import (
    is_valid_voice,
    normalize_provider,
    provider_label,
    provider_model,
    provider_voice_ids,
    public_tts_config,
)
from graph.runner import TERMINAL_STATUSES, RunConflict
from graph.state import EpisodeState
from graph.versions import (
    VersionConflict,
    VersionManager,
    episode_language,
    episode_script,
    script_hash,
    version_dir,
)
from memory.models import (
    CHARACTER_HISTORY_LIMIT,
    CharacterBible,
    EpisodeBrief,
    SeriesBible,
)
from memory.store import DEFAULT_SERIES_ID, PronunciationLocked
from tools.tts import TTSRequestError, tts_provider_name
from tools.voice_samples import sample_path, sample_text

router = APIRouter(prefix="/api", dependencies=[Depends(require_user)])

POLL_SECONDS = 0.8
KEEPALIVE_SECONDS = 15.0

ARTIFACTS: dict[str, tuple[str, str, str, bool]] = {
    # key: (relative path, media type, download suffix, always download)
    "outline": ("outline.md", "text/markdown; charset=utf-8", ".md", True),
    "script": ("script.md", "text/markdown; charset=utf-8", ".md", True),
    "polished-script": ("polished_script.md", "text/markdown; charset=utf-8", ".md", True),
    "tts-script": ("tts_script.json", "application/json", ".json", False),
    "continuity": ("continuity.json", "application/json", ".json", False),
    "critic": ("critic.json", "application/json", ".json", False),
    "outline-review": ("outline_review.json", "application/json", ".json", False),
    "scene-plan": ("scene_plan.json", "application/json", ".json", False),
    "audio": ("audio/episode.mp3", "audio/mpeg", ".mp3", False),
    "narration": ("audio/narration.mp3", "audio/mpeg", ".mp3", False),
    "sfx-plan": ("audio/sfx/plan.json", "application/json", ".json", False),
    "sfx-manifest": ("audio/sfx/manifest.json", "application/json", ".json", False),
    "video": ("video/episode.mp4", "video/mp4", ".mp4", False),
    "package": ("package/episode.zip", "application/zip", ".zip", True),
    "manifest": ("package/manifest.json", "application/json", ".json", False),
}

IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def _runtime(request: Request) -> Any:
    return request.app.state.runtime


async def _request_keys(request: Request) -> UserKeys:
    """Keys saved to the signed-in account; headers only when none are saved."""
    user = getattr(getattr(request, "state", None), "user", None)
    store = getattr(_runtime(request), "store", None)
    if user and store is not None:
        saved = await store.get_user_keys(user["id"])
        if saved:
            return UserKeys.from_saved(saved)
    return UserKeys.from_headers(request.headers)


async def _user_keys(
    request: Request, *, llm: bool = True, tts: bool = True
) -> UserKeys | None:
    """The director's own keys, or None when the server's keys apply as they are.

    ``user`` mode refuses a request without the keys this action needs;
    ``fallback`` mode refuses only when the server has no key to fill the gap.
    Either way the refusal comes before anything is created or spent.
    """
    settings = _runtime(request).settings
    mode = settings.resolved_key_mode
    if mode == "server":
        return None
    keys = await _request_keys(request)
    if mode == "user":
        gaps = keys.missing(llm=llm, tts=tts)
    else:
        merged = keys.apply(settings)
        gaps = []
        if llm and not merged.llm_key:
            gaps.append("an LLM key, URL and model")
        if tts and not merged.tts_available:
            gaps.append("an ElevenLabs or Google TTS key")
        if not gaps and keys.is_empty:
            return None  # the shared server keys cover everything
    if gaps:
        shared = " (this studio has no shared one)" if mode == "fallback" else ""
        raise HTTPException(
            status_code=401,
            detail=(
                "Add your own API keys in Settings to do this — missing "
                + " and ".join(gaps)
                + shared
                + "."
            ),
        )
    return keys


@asynccontextmanager
async def _keyed_runtime(request: Request, keys: UserKeys | None) -> AsyncIterator[Any]:
    """A runtime for one request that calls providers with the director's keys."""
    base = _runtime(request)
    runtime = base.with_keys(keys)
    try:
        yield runtime
    finally:
        if runtime is not base:
            await runtime.aclose_keyed()


def _manager(request: Request) -> Any:
    return request.app.state.manager


def _graph(request: Request) -> Any:
    return request.app.state.graph


async def _require_episode(request: Request, episode_id: str) -> dict[str, Any]:
    """The episode, if it exists and the user owns its series (or is an admin)."""
    store = _runtime(request).store
    row = await store.get_episode(episode_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Episode not found")
    series = await store.get_series(row.get("series_id") or DEFAULT_SERIES_ID)
    if series is None or not can_access(current_user(request), series):
        # Same answer as a missing episode: others' work is not even confirmed.
        raise HTTPException(status_code=404, detail="Episode not found")
    return row


async def _require_series(request: Request, series_id: str) -> dict[str, Any]:
    """The series, if it exists and the user owns it (or is an admin)."""
    record = await _runtime(request).store.get_series(series_id)
    if record is None:
        record = await _runtime(request).store.find_series_by_slug(series_id)
    if record is None or not can_access(current_user(request), record):
        raise HTTPException(status_code=404, detail="Series not found")
    return record


async def _series_cards(
    request: Request, records: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    runtime = _runtime(request)
    if records is None:
        records = await runtime.store.list_series(owner_id=owner_filter(request))
    cards: list[dict[str, Any]] = []
    for record in records:
        series_id = record["id"]
        counts = await runtime.store.series_counts(series_id)
        characters = await runtime.store.get_character_bible(series_id)
        latest = await runtime.store.latest_episode(series_id)
        cover_url = None
        if latest and latest.get("thumbnail_path"):
            cover_url = image_url(latest["id"], str(latest["thumbnail_path"]))
        cards.append(
            series_card(
                record,
                counts=counts,
                cast_count=len(characters.characters),
                cover_url=cover_url,
            )
        )
    return cards


async def _series_card(request: Request, record: dict[str, Any]) -> dict[str, Any]:
    cards = await _series_cards(request, [record])
    return cards[0]


# --------------------------------------------------------------------- engine
@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    """Public (container health check); episode counts only for a signed-in user."""
    runtime = _runtime(request)
    user = await optional_user(request)
    rows: list[dict[str, Any]] = []
    if user is not None:
        owner = None if user.get("role") == "admin" else user["id"]
        rows = await runtime.store.list_episodes(limit=100, owner_id=owner)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return {
        "status": "ok",
        "app": runtime.settings.app_name,
        "version": runtime.settings.app_version,
        "time": now_iso(),
        "features": runtime.settings.feature_flags(),
        "episodes": len(rows),
        "by_status": counts,
    }


@router.get("/config")
async def config(request: Request) -> dict[str, Any]:
    settings = _runtime(request).settings
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "features": settings.feature_flags(),
        "languages": public_languages(),
        "engine": {
            "provider": settings.active_llm_provider,
            "model": settings.llm_name,
            "tts_model": settings.tts_model,
            "tts_provider": settings.resolved_tts_provider,
            "sfx_model": settings.sfx_model,
            "sfx_sidecar": settings.sfx_sidecar_url if settings.sfx_available else "",
            "image_model": settings.image_model,
            "video": f"{settings.video_width}x{settings.video_height}@{settings.video_fps}",
        },
        "pipeline": {
            "outline_candidates": settings.outline_candidates,
            "outline_threshold": settings.outline_score_threshold,
            "max_outline_iterations": settings.max_outline_iterations,
            "script_threshold": settings.script_score_threshold,
            "max_script_iterations": settings.max_script_iterations,
            "max_scenes": settings.max_scenes,
            "max_concurrent_runs": settings.max_concurrent_runs,
        },
        "formulas": FORMULAS,
        "tones": TONE_PRESETS,
        "lengths": LENGTH_OPTIONS,
        "tts": public_tts_config(settings),
        "voices": list(provider_voice_ids(settings.resolved_tts_provider)),
        "api_url": "/api",
    }


@router.post("/keys/check")
async def check_user_keys(request: Request) -> dict[str, Any]:
    """Try the keys the browser sends, with the cheapest call each provider has."""
    keys = UserKeys.from_headers(request.headers)
    return {"results": await check_keys(keys, _runtime(request).settings)}


# -------------------------------------------------------------------- genres
@router.get("/genres")
async def genres() -> dict[str, Any]:
    return {"genres": public_genres(), "last_reviewed": LAST_REVIEWED}


# -------------------------------------------------------------------- series
@router.get("/series")
async def list_series(
    request: Request,
    include_archived: bool = Query(default=True),
) -> dict[str, Any]:
    records = await _runtime(request).store.list_series(
        include_archived=include_archived, owner_id=owner_filter(request)
    )
    cards = await _series_cards(request, records)
    return {"series": cards, "count": len(cards)}


@router.post("/series/ideas")
async def generate_series_ideas(
    request: Request, body: ConceptIdeasRequest
) -> dict[str, Any]:
    keys = await _user_keys(request, tts=False)
    engines: list[dict[str, Any]] = []
    for engine_id in body.engine_ids:
        engine = get_genre(engine_id)
        if engine is None:
            raise HTTPException(status_code=400, detail=f"Unknown genre engine: {engine_id}")
        engines.append(engine)
    async with _keyed_runtime(request, keys) as runtime, language_scope(body.language):
        concepts = await concept_strategist.run(
            AgentContext(settings=runtime.settings, llm=runtime.llm),
            engines=engines,
            audience=body.audience,
            platform=body.platform,
            target_length_minutes=body.target_length_minutes,
            season_length=body.season_length,
            heat=body.heat,
            tension=body.tension,
            humor=body.humor,
            notes=body.notes,
            count=3,
        )
    for concept in concepts:
        concept.language = body.language
    return {
        "concepts": [concept.model_dump() for concept in concepts],
        "meta": {
            "engine_ids": body.engine_ids,
            "last_reviewed": LAST_REVIEWED,
            "disclaimer": (
                "Trend relevance is a curated hypothesis, not a guarantee. "
                "Specificity and execution decide the outcome."
            ),
        },
    }


@router.post("/series/own-story")
async def shape_own_story(request: Request, body: OwnStoryRequest) -> dict[str, Any]:
    """Prepare a story the director wrote, without changing what happens in it."""
    keys = await _user_keys(request, tts=False)
    async with _keyed_runtime(request, keys) as runtime, language_scope(body.language):
        concept = await own_story.run(
            AgentContext(settings=runtime.settings, llm=runtime.llm),
            story=body.story.strip(),
            title=body.title.strip(),
            audience=body.audience,
            platform=body.platform,
            target_length_minutes=body.target_length_minutes,
            season_length=body.season_length,
            notes=body.notes.strip(),
        )
    concept.language = body.language
    return {"concept": concept.model_dump()}


@router.post("/series", status_code=201)
async def create_series(request: Request, body: CreateSeriesRequest) -> dict[str, Any]:
    runtime = _runtime(request)
    concept = body.concept
    bible = concept_strategist.concept_to_bible(concept)
    characters = concept_strategist.concept_to_characters(concept)
    if body.narrator_voice and body.narrator_voice.strip():
        provider = _series_provider(request, body.tts_provider)
        bible.narrator_voices = {
            provider: _narrator_cast(provider, body.narrator_voice)["NARRATOR"]
        }
    record = await runtime.store.create_series(
        bible=bible, characters=characters, owner_id=current_user(request)["id"]
    )
    card = await _series_card(request, record)
    return {"series": card}


@router.get("/series/{series_id}")
async def get_series(request: Request, series_id: str) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    runtime = _runtime(request)
    bible = await runtime.store.get_series_bible(record["id"])
    characters = await runtime.store.get_character_bible(record["id"])
    card = await _series_card(request, record)
    return {
        "series": card,
        "bible": bible.model_dump(),
        "characters": characters.model_dump(),
    }


@router.patch("/series/{series_id}")
async def update_series(
    request: Request, series_id: str, body: UpdateSeriesRequest
) -> dict[str, Any]:
    runtime = _runtime(request)
    record = await _require_series(request, series_id)
    if body.status and body.status != record.get("status"):
        updated = await runtime.store.update_series_status(record["id"], body.status)
        if updated:
            record = updated
    bible = await runtime.store.get_series_bible(record["id"])
    fields = {
        "title": body.title,
        "logline": body.logline,
        "audience": body.audience,
        "platform": body.platform,
        "release_cadence": body.release_cadence,
        "language": body.language,
    }
    patch: dict[str, Any] = {
        key: value.strip() for key, value in fields.items() if value is not None
    }
    if body.narrator_voice is not None:
        provider = _series_provider(request, body.tts_provider)
        voices = dict(bible.narrator_voices)
        if body.narrator_voice.strip():
            voices[provider] = _narrator_cast(provider, body.narrator_voice)["NARRATOR"]
        else:
            voices.pop(provider, None)
        patch["narrator_voices"] = voices
    if patch:
        bible = bible.model_copy(update=patch)
        await runtime.store.save_series_bible(record["id"], bible)
        record = await runtime.store.get_series(record["id"]) or record
    return {"series": await _series_card(request, record)}


@router.post("/series/{series_id}/translate", status_code=201)
async def translate_series(
    request: Request, series_id: str, body: TranslateSeriesRequest
) -> dict[str, Any]:
    """A new series: this one's bible and characters in another language.

    The original and its episodes are untouched. Episodes made in the copy
    are written and voiced in the new language.
    """
    record = await _require_series(request, series_id)
    store = _runtime(request).store
    bible = await store.get_series_bible(record["id"])
    target = language(body.language)
    if bible.language == target.id:
        raise HTTPException(status_code=400, detail=f"This series is already in {target.label}.")
    characters = await store.get_character_bible(record["id"])
    keys = await _user_keys(request, tts=False)
    async with _keyed_runtime(request, keys) as runtime:
        if runtime.settings.is_demo:
            raise HTTPException(
                status_code=400,
                detail="Translating needs a writing model. Add an LLM key in Settings.",
            )
        try:
            new_bible, new_characters = await series_translator.run(
                AgentContext(settings=runtime.settings, llm=runtime.llm),
                bible=bible,
                characters=characters,
                target=target.id,
            )
        except LLMError as exc:
            raise HTTPException(
                status_code=502,
                detail="The writing model could not finish the translation. Try again.",
            ) from exc
    new_bible.translated_from = record["id"]
    new_bible.updated_at = ""
    new_characters.updated_at = ""
    created = await store.create_series(
        bible=new_bible, characters=new_characters, owner_id=current_user(request)["id"]
    )
    return {"series": await _series_card(request, created)}


@router.get("/series/{series_id}/episodes")
async def list_series_episodes(
    request: Request,
    series_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    rows = await _runtime(request).store.list_episodes(
        limit=limit, offset=offset, series_id=record["id"]
    )
    also_in = await _runtime(request).store.ready_languages([row["id"] for row in rows])
    return {
        "episodes": [
            episode_card(row, record, also_in.get(row["id"])) for row in rows
        ],
        "count": len(rows),
    }


@router.get("/series/{series_id}/bibles")
async def get_series_bibles(request: Request, series_id: str) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    runtime = _runtime(request)
    return {
        "series": (await runtime.store.get_series_bible(record["id"])).model_dump(),
        "characters": (
            await runtime.store.get_character_bible(record["id"])
        ).model_dump(),
    }


@router.put("/series/{series_id}/bibles/series")
async def put_series_bible(
    request: Request, series_id: str, body: SeriesBible
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    saved = await _runtime(request).store.save_series_bible(record["id"], body)
    return saved.model_dump()


@router.put("/series/{series_id}/bibles/characters")
async def put_character_bible(
    request: Request, series_id: str, body: CharacterBible
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    saved = await _runtime(request).store.save_character_bible(record["id"], body)
    return saved.model_dump()


# ------------------------------------------------------------------- episodes
@router.get("/episodes")
async def list_episodes(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    series_id: str | None = Query(default=None, max_length=80),
) -> dict[str, Any]:
    runtime = _runtime(request)
    owner = owner_filter(request)
    rows = await runtime.store.list_episodes(
        limit=limit, offset=offset, series_id=series_id, owner_id=owner
    )
    records = {
        record["id"]: record for record in await runtime.store.list_series(owner_id=owner)
    }
    also_in = await runtime.store.ready_languages([row["id"] for row in rows])
    return {
        "episodes": [
            episode_card(row, records.get(row.get("series_id") or ""), also_in.get(row["id"]))
            for row in rows
        ],
        "count": len(rows),
    }


def _narrator_cast(provider: str, narrator_voice: str | None) -> dict[str, str]:
    voice = (narrator_voice or "").strip()
    if not voice:
        return {}
    if not is_valid_voice(provider, voice):
        raise HTTPException(
            status_code=400,
            detail=f"Voice '{voice}' is not available on {provider_label(provider)}",
        )
    return {"NARRATOR": voice}


def _series_provider(request: Request, requested: str | None) -> str:
    settings = _runtime(request).settings
    return normalize_provider(requested or settings.resolved_tts_provider)


@router.post("/episodes", status_code=202)
async def create_episode(request: Request, body: CreateEpisodeRequest) -> dict[str, Any]:
    keys = await _user_keys(request)
    settings = keys.apply(_runtime(request).settings) if keys else _runtime(request).settings
    series_id = body.series_id or DEFAULT_SERIES_ID
    series_record = await _require_series(request, series_id)
    series_id = series_record["id"]
    provider = body.tts_provider or settings.resolved_tts_provider
    voice_cast = _narrator_cast(provider, body.narrator_voice)
    series_bible = await _runtime(request).store.get_series_bible(series_id)
    written_in = series_bible.language
    if not voice_cast:
        series_voice = series_bible.narrator_voices.get(provider)
        if is_valid_voice(provider, series_voice):
            voice_cast = {"NARRATOR": str(series_voice)}
    brief = EpisodeBrief(
        formula=body.formula.strip(),
        goal=body.goal.strip(),
        target_length_minutes=body.target_length_minutes,
        tone=body.tone.strip(),
        open_threads=[thread.strip() for thread in body.open_threads if thread.strip()],
        title_hint=(body.title_hint or "").strip() or None,
        tts_provider=provider,
        voice_cast=voice_cast,
        narration_style=body.narration_style,
        announce_speakers=body.announce_speakers,
        storytelling=body.storytelling,
        also_languages=[code for code in dict.fromkeys(body.also_languages) if code != written_in],
    )
    return await _launch_episode(request, series_id=series_id, brief=brief, keys=keys)


async def _launch_episode(
    request: Request,
    *,
    series_id: str,
    brief: EpisodeBrief,
    extra_state: dict[str, Any] | None = None,
    note: str = "",
    keys: UserKeys | None = None,
) -> dict[str, Any]:
    runtime = _runtime(request)
    manager = _manager(request)
    if keys is not None:
        keyed = keys.apply(runtime.settings)
        provider = brief.tts_provider or keyed.resolved_tts_provider
        if not keyed.tts_provider_available(provider):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"{provider_label(provider)} narration needs your key: add it in "
                    "Settings or pick the other narration engine."
                ),
            )
    series_bible = await runtime.store.get_series_bible(series_id)
    episode_id = f"ep-{uuid4().hex[:10]}"
    title = brief.title_hint or "Untitled episode"
    row = await runtime.store.create_episode(
        episode_id=episode_id,
        title=title,
        brief=brief.model_dump(),
        series_id=series_id,
        genre=brief.formula,
        tone=brief.tone,
    )
    initial: EpisodeState = {
        "episode_id": episode_id,
        "series_id": series_id,
        "episode_number": row.get("episode_number"),
        "series_bible": series_bible.model_dump(),
        "brief": brief.model_dump(),
        "title": title,
        "status": "queued",
        "stage": "waiting for the room",
        "approvals": [],
        "logs": [
            {
                "ts": now_iso(),
                "node": "studio",
                "level": "human",
                "message": (
                    f"Brief received for {series_bible.title} · {brief.formula} · "
                    f"{brief.target_length_minutes} min target"
                    + (f" · {note}" if note else "")
                ),
            }
        ],
        **(extra_state or {}),
    }
    try:
        await manager.start(episode_id, initial, keys)
    except RunConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "id": episode_id,
        "series_id": series_id,
        "episode_number": row.get("episode_number"),
        "status": "queued",
        "stream": f"/api/episodes/{episode_id}/stream",
    }


@router.get("/episodes/{episode_id}")
async def get_episode(request: Request, episode_id: str) -> dict[str, Any]:
    await _require_episode(request, episode_id)
    return await build_summary(_runtime(request), _graph(request), episode_id)


@router.get("/episodes/{episode_id}/stream")
async def stream_episode(request: Request, episode_id: str) -> StreamingResponse:
    runtime = _runtime(request)
    graph = _graph(request)
    await _require_episode(request, episode_id)

    async def generate():
        yield "retry: 2000\n\n"
        last_fingerprint: str | None = None
        last_keepalive = asyncio.get_running_loop().time()
        while True:
            if await request.is_disconnected():
                return
            try:
                summary = await build_summary(runtime, graph, episode_id)
            except KeyError:
                yield 'event: gone\ndata: {"detail":"Episode not found"}\n\n'
                return
            except Exception as exc:  # noqa: BLE001 - keep the room connected
                payload = json.dumps({"detail": str(exc)[:500]})
                yield f"event: error\ndata: {payload}\n\n"
                return

            fingerprint = summary["fingerprint"]
            if fingerprint != last_fingerprint:
                data = json.dumps(summary, ensure_ascii=False, default=str)
                yield f"event: state\ndata: {data}\n\n"
                last_fingerprint = fingerprint
                last_keepalive = asyncio.get_running_loop().time()

            if summary["status"] in TERMINAL_STATUSES:
                yield "event: done\ndata: {}\n\n"
                return

            now = asyncio.get_running_loop().time()
            if now - last_keepalive >= KEEPALIVE_SECONDS:
                yield ": keep-alive\n\n"
                last_keepalive = now
            await asyncio.sleep(POLL_SECONDS)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/episodes/{episode_id}/resume", status_code=202)
async def resume_episode(
    request: Request, episode_id: str, body: ResumeRequest
) -> dict[str, Any]:
    manager = _manager(request)
    graph = _graph(request)
    await _require_episode(request, episode_id)
    keys = await _user_keys(request)
    if body.action == "edit" and not (body.content or "").strip():
        raise HTTPException(status_code=400, detail="Edited content cannot be empty")

    snapshot = await graph.aget_state(manager.config(episode_id))
    interrupts = list(getattr(snapshot, "interrupts", None) or [])
    if not interrupts:
        raise HTTPException(status_code=409, detail="This episode is not waiting for a review")
    payload = interrupts[0].value if isinstance(interrupts[0].value, dict) else {}
    allowed = payload.get("actions") or []
    if allowed and body.action not in allowed:
        raise HTTPException(
            status_code=400,
            detail=f"Action '{body.action}' is not available at this gate",
        )

    decision = body.model_dump(exclude_none=True)
    decision["notes"] = (decision.get("notes") or "").strip()
    try:
        await manager.resume(episode_id, decision, keys)
    except RunConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "action": body.action}


@router.post("/episodes/{episode_id}/continue", status_code=202)
async def continue_episode(request: Request, episode_id: str) -> dict[str, Any]:
    await _require_episode(request, episode_id)
    keys = await _user_keys(request)
    try:
        await _manager(request).continue_run(episode_id, keys)
    except RunConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True}


@router.post("/episodes/{episode_id}/cancel", status_code=202)
async def cancel_episode(request: Request, episode_id: str) -> dict[str, Any]:
    row = await _require_episode(request, episode_id)
    if row["status"] in TERMINAL_STATUSES:
        return {"ok": True, "status": row["status"]}
    await _manager(request).cancel(episode_id)
    return {"ok": True, "status": "cancelled"}


# -------------------------------------------------------- language versions
def _versions(request: Request) -> VersionManager:
    return request.app.state.versions


@router.get("/episodes/{episode_id}/versions")
async def list_versions(request: Request, episode_id: str) -> dict[str, Any]:
    """The languages this episode's script exists in, the original first."""
    await _require_episode(request, episode_id)
    values = await _versions(request).values(episode_id)
    source = script_hash(episode_script(values))
    rows = await _runtime(request).store.list_episode_versions(episode_id)
    return {
        "original": episode_language(values),
        "versions": [version_payload(episode_id, row, source) for row in rows],
    }


@router.post("/episodes/{episode_id}/versions", status_code=202)
async def create_version(
    request: Request, episode_id: str, body: EpisodeVersionRequest
) -> dict[str, Any]:
    """Translate and voice this episode's script in another language."""
    row = await _require_episode(request, episode_id)
    if row["status"] != "completed":
        raise HTTPException(
            status_code=409, detail="Finish and approve the episode first, then add a language."
        )
    keys = await _user_keys(request)
    settings = keys.apply(_runtime(request).settings) if keys else _runtime(request).settings
    if settings.is_demo:
        raise HTTPException(
            status_code=400,
            detail="Translating needs a writing model. Add an LLM key in Settings.",
        )
    try:
        await _versions(request).start(episode_id, body.language, keys)
    except VersionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "language": body.language}


@router.get("/episodes/{episode_id}/versions/{code}/{kind}")
async def download_version(
    request: Request,
    episode_id: str,
    code: Literal["en", "fr"],
    kind: Literal["audio", "script"],
    download: bool = Query(default=False),
) -> FileResponse:
    row = await _require_episode(request, episode_id)
    runtime = _runtime(request)
    version = await runtime.store.get_episode_version(episode_id, code)
    data = (version or {}).get("data") or {}
    relative = data.get("audio_path") if kind == "audio" else f"{version_dir(code)}/script.md"
    path = runtime.artifacts.resolve(episode_id, relative) if version and relative else None
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="This version is not ready yet")
    title = slugify(data.get("title") or row.get("title") or episode_id) or episode_id
    suffix, media_type = (
        (".mp3", "audio/mpeg") if kind == "audio" else (".md", "text/markdown; charset=utf-8")
    )
    return FileResponse(
        path, media_type=media_type, filename=f"{title}-{code}{suffix}" if download else None
    )


# ---------------------------------------------------------------- artifacts
@router.get("/episodes/{episode_id}/artifacts/{artifact}")
async def download_artifact(
    request: Request,
    episode_id: str,
    artifact: str,
    download: bool = Query(default=False),
) -> FileResponse:
    row = await _require_episode(request, episode_id)
    spec = ARTIFACTS.get(artifact)
    if spec is None:
        raise HTTPException(status_code=404, detail="Unknown artifact")
    relative, media_type, suffix, always_download = spec
    runtime = _runtime(request)
    path = runtime.artifacts.resolve(episode_id, relative)
    if artifact == "audio" and not path.is_file():
        # Older/partial runs may only have the narration master.
        path = runtime.artifacts.resolve(episode_id, "audio/narration.mp3")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Artifact is not ready yet")
    filename = None
    if download or always_download:
        base = slugify(row.get("outline_title") or row.get("title") or episode_id) or episode_id
        filename = f"{base}{suffix}"
    return FileResponse(path, media_type=media_type, filename=filename)


@router.get("/episodes/{episode_id}/sfx/{name}")
async def get_sfx(request: Request, episode_id: str, name: str) -> FileResponse:
    await _require_episode(request, episode_id)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}\.wav", name):
        raise HTTPException(status_code=404, detail="SFX cue not found")
    path = _runtime(request).artifacts.resolve(episode_id, f"audio/sfx/{name}")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="SFX cue not found")
    return FileResponse(path, media_type="audio/wav")


@router.get("/episodes/{episode_id}/images/{name}")
async def get_image(request: Request, episode_id: str, name: str) -> FileResponse:
    await _require_episode(request, episode_id)
    media_type = IMAGE_TYPES.get(Path(name).suffix.lower())
    if media_type is None or name.startswith("."):
        raise HTTPException(status_code=404, detail="Image not found")
    path = _runtime(request).artifacts.resolve(episode_id, f"images/{name}")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(path, media_type=media_type)


# ------------------------------------------------------- legacy bible aliases
@router.get("/bibles")
async def get_bibles(
    request: Request, series_id: str = Query(default=DEFAULT_SERIES_ID)
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    runtime = _runtime(request)
    series = await runtime.store.get_series_bible(record["id"])
    characters = await runtime.store.get_character_bible(record["id"])
    return {
        "series": series.model_dump(),
        "characters": characters.model_dump(),
    }


@router.get("/bibles/series")
async def get_series_bible(
    request: Request, series_id: str = Query(default=DEFAULT_SERIES_ID)
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    return (await _runtime(request).store.get_series_bible(record["id"])).model_dump()


@router.put("/bibles/series")
async def put_series_bible_legacy(
    request: Request,
    body: SeriesBible,
    series_id: str = Query(default=DEFAULT_SERIES_ID),
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    saved = await _runtime(request).store.save_series_bible(record["id"], body)
    return saved.model_dump()


@router.get("/bibles/characters")
async def get_character_bible(
    request: Request, series_id: str = Query(default=DEFAULT_SERIES_ID)
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    return (
        await _runtime(request).store.get_character_bible(record["id"])
    ).model_dump()


@router.put("/bibles/characters")
async def put_character_bible_legacy(
    request: Request,
    body: CharacterBible,
    series_id: str = Query(default=DEFAULT_SERIES_ID),
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    saved = await _runtime(request).store.save_character_bible(record["id"], body)
    return saved.model_dump()


# ------------------------------------------------------------ pronunciation
@router.get("/series/{series_id}/pronunciations")
async def list_pronunciations(request: Request, series_id: str) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    entries = await _runtime(request).store.list_pronunciations(record["id"])
    return {"pronunciations": [entry.model_dump() for entry in entries], "count": len(entries)}


@router.put("/series/{series_id}/pronunciations/{term}")
async def save_pronunciation(
    request: Request, series_id: str, term: str, body: PronunciationRequest
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    if len(term) > 80:
        raise HTTPException(status_code=400, detail="Term is too long")
    try:
        entry = await _runtime(request).store.save_pronunciation(
            record["id"], term, body.say_as, body.note
        )
    except PronunciationLocked as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return entry.model_dump()


@router.post("/series/{series_id}/pronunciations/{term}/lock")
async def lock_pronunciation(
    request: Request, series_id: str, term: str, body: PronunciationLockRequest
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    entry = await _runtime(request).store.set_pronunciation_lock(
        record["id"], term, body.locked
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Pronunciation not found")
    return entry.model_dump()


@router.post("/series/{series_id}/pronunciations/{term}/accept")
async def accept_pronunciation(request: Request, series_id: str, term: str) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    entry = await _runtime(request).store.accept_pronunciation(record["id"], term)
    if entry is None:
        raise HTTPException(status_code=404, detail="Pronunciation not found")
    return entry.model_dump()


@router.post("/series/{series_id}/pronunciations/suggest")
async def suggest_pronunciations(
    request: Request, series_id: str, body: PronunciationSuggestRequest
) -> dict[str, Any]:
    """Scan an episode's script for risky words and add them as suggestions."""
    record = await _require_series(request, series_id)
    keys = await _user_keys(request, tts=False)
    runtime = _runtime(request)
    store = runtime.store
    if body.episode_id:
        episode = await _require_episode(request, body.episode_id)
        if (episode.get("series_id") or DEFAULT_SERIES_ID) != record["id"]:
            raise HTTPException(status_code=400, detail="Episode belongs to another series")
        candidates = [episode]
    else:
        candidates = await store.list_episodes(limit=20, series_id=record["id"])
    script = ""
    scanned: str | None = None
    for episode in candidates:
        for name in ("polished_script.md", "script.md"):
            try:
                script = runtime.artifacts.read_text(episode["id"], name)
            except (OSError, ValueError):
                continue
            if script.strip():
                scanned = episode["id"]
                break
        if scanned:
            break
    if not scanned:
        raise HTTPException(status_code=404, detail="No episode script to scan yet")
    series_bible = await store.get_series_bible(record["id"])
    async with _keyed_runtime(request, keys) as keyed, language_scope(series_bible.language):
        suggestions = await pronunciation_scout.run(
            AgentContext(settings=keyed.settings, llm=keyed.llm),
            series=series_bible,
            characters=await store.get_character_bible(record["id"]),
            script=script,
            skip=await store.pronunciation_skip_keys(record["id"]),
        )
    added = await store.add_pronunciation_suggestions(
        record["id"], [(item.term, item.say_as, item.reason) for item in suggestions]
    )
    return {
        "episode_id": scanned,
        "added": [entry.model_dump() for entry in added],
        "count": len(added),
    }


@router.delete("/series/{series_id}/pronunciations/{term}")
async def delete_pronunciation(request: Request, series_id: str, term: str) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    try:
        deleted = await _runtime(request).store.delete_pronunciation(record["id"], term)
    except PronunciationLocked as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="Pronunciation not found")
    return {"ok": True}


@router.post("/series/{series_id}/pronunciations/preview")
async def preview_pronunciation(
    request: Request, series_id: str, body: PronunciationPreviewRequest
) -> Response:
    """Speak a short sample with a candidate respelling (uses a few voice credits)."""
    record = await _require_series(request, series_id)
    keys = await _user_keys(request, llm=False)
    async with _keyed_runtime(request, keys) as runtime:
        return await _speak_preview(runtime, record["id"], body, keys)


async def _speak_preview(
    runtime: Any, series_id: str, body: PronunciationPreviewRequest, keys: UserKeys | None
) -> Response:
    provider = body.tts_provider or runtime.settings.resolved_tts_provider
    voice = _narrator_cast(provider, body.narrator_voice).get("NARRATOR")
    lexicon = await runtime.store.pronunciation_map(series_id)
    if body.say_as and body.say_as.strip():
        lexicon = {
            key: value for key, value in lexicon.items() if key.casefold() != body.term.casefold()
        }
        lexicon[body.term] = body.say_as.strip()
    sample = (body.sample or "").strip() or body.term
    out_path = runtime.settings.resolved_data_dir / "previews" / f"{uuid4().hex}.mp3"
    try:
        spoken = await runtime.tts.preview(
            text=sample,
            out_path=out_path,
            provider=provider,
            voice=voice,
            pronunciations=lexicon,
            language=(await runtime.store.get_series_bible(series_id)).language,
        )
        audio = out_path.read_bytes()
    except TTSRequestError as exc:
        raise _preview_failed(exc, provider, keys) from exc
    finally:
        out_path.unlink(missing_ok=True)
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"X-Spoken-Text": quote(spoken), "Cache-Control": "no-store"},
    )


def _preview_failed(exc: TTSRequestError, provider: str, keys: UserKeys | None) -> HTTPException:
    problem = explain(
        exc.status,
        str(exc),
        provider=tts_provider_name(provider),
        role="narration",
        then="try the preview again",
    )
    message = str(problem) if problem else f"Preview failed: {exc}"
    message = keys.redact(message) if keys else message
    status = {"credit": 402, "limit": 429, "key": 401, "busy": 503}[problem.kind] if problem else 502
    return HTTPException(status_code=status, detail=message)


# ------------------------------------------------------------ voice samples
@router.post("/voices/preview")
async def preview_voice(request: Request, body: VoicePreviewRequest) -> Response:
    """Hear a narrator voice. Each sample is spoken once, then served from disk for free."""
    settings = _runtime(request).settings
    provider = normalize_provider(body.tts_provider or settings.resolved_tts_provider)
    voice = _narrator_cast(provider, body.voice)["NARRATOR"]
    text = sample_text(body.language, body.text)
    path = sample_path(
        settings.resolved_data_dir,
        provider=provider,
        model=provider_model(provider, settings),
        voice=voice,
        language=body.language,
        text=text,
    )
    if not path.exists():
        keys = await _user_keys(request, llm=False)
        partial = path.with_name(f"{path.stem}.{uuid4().hex}.part")
        try:
            async with _keyed_runtime(request, keys) as runtime:
                await runtime.tts.preview(
                    text=text,
                    out_path=partial,
                    provider=provider,
                    voice=voice,
                    language=body.language,
                )
            partial.replace(path)  # atomic: a half-written sample is never served
        except TTSRequestError as exc:
            raise _preview_failed(exc, provider, keys) from exc
        finally:
            partial.unlink(missing_ok=True)
        cache = "miss"
    else:
        cache = "hit"
    return Response(
        content=path.read_bytes(),
        media_type="audio/mpeg",
        headers={"X-Preview-Cache": cache, "Cache-Control": "private, max-age=86400"},
    )


# ------------------------------------------------------- character evolution
def _snapshot_label(snapshot: dict[str, Any]) -> str:
    if snapshot.get("episode_number"):
        return f"Ep {snapshot['episode_number']}"
    return f"snapshot #{snapshot['id']}"


@router.get("/series/{series_id}/characters/evolution")
async def character_evolution(request: Request, series_id: str) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    store = _runtime(request).store
    current = await store.get_character_bible(record["id"])
    snapshots = await store.list_character_snapshots(record["id"])
    return {
        "series_id": record["id"],
        "characters": current.model_dump(),
        "snapshots": snapshots,
        "count": len(snapshots),
    }


@router.post("/series/{series_id}/characters/rollback")
async def rollback_characters(
    request: Request, series_id: str, body: RollbackCharactersRequest
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    store = _runtime(request).store
    snapshot = await store.get_character_snapshot(record["id"], body.snapshot_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Character snapshot not found")
    restored = CharacterBible.model_validate(snapshot["data"])
    saved = await store.save_character_bible(record["id"], restored)
    rollback = await store.record_character_snapshot(
        record["id"],
        saved,
        kind="rollback",
        note=f"Rolled back to {_snapshot_label(snapshot)}",
    )
    return {"characters": saved.model_dump(), "snapshot": rollback}


@router.patch("/series/{series_id}/characters/{character_id}")
async def edit_character(
    request: Request, series_id: str, character_id: str, body: EditCharacterRequest
) -> dict[str, Any]:
    record = await _require_series(request, series_id)
    store = _runtime(request).store
    bible = await store.get_character_bible(record["id"])
    by_id = bible.character_map()
    character = by_id.get(character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Character not found")

    changed: list[str] = []
    for field in ("arc_state", "desire", "fear", "secret"):
        value = getattr(body, field)
        if value is not None and value.strip() != getattr(character, field):
            setattr(character, field, value.strip())
            changed.append(field.replace("_", " "))
    for other, dynamic in (body.relationships or {}).items():
        if other not in by_id or other == character_id:
            raise HTTPException(status_code=400, detail=f"Unknown character '{other}'")
        if dynamic.strip() and character.relationships.get(other) != dynamic.strip():
            character.relationships[other] = dynamic.strip()
            changed.append(f"relationship with {by_id[other].name}")
    if not changed:
        raise HTTPException(status_code=400, detail="Nothing changed")

    note = body.note.strip()
    summary = f"Director edit: {', '.join(changed)}" + (f" — {note}" if note else "") + "."
    character.history = (character.history + [summary])[-CHARACTER_HISTORY_LIMIT:]
    saved = await store.save_character_bible(record["id"], bible)
    snapshot = await store.record_character_snapshot(
        record["id"],
        saved,
        kind="edit",
        changes=[
            {
                "character_id": character_id,
                "summary": summary,
                "arc_state": character.arc_state,
                "relationships": body.relationships or {},
                "revealed": [],
            }
        ],
        note=f"Edited {character.name}",
    )
    return {"characters": saved.model_dump(), "snapshot": snapshot}


@router.post("/episodes/{episode_id}/rerun", status_code=202)
async def rerun_episode(
    request: Request, episode_id: str, body: RerunEpisodeRequest
) -> dict[str, Any]:
    """Produce the episode again from a chosen cast state, as a new episode."""
    original = await _require_episode(request, episode_id)
    keys = await _user_keys(request)
    series_id = original.get("series_id") or DEFAULT_SERIES_ID
    await _require_series(request, series_id)
    store = _runtime(request).store
    if body.snapshot_id is not None:
        snapshot = await store.get_character_snapshot(series_id, body.snapshot_id)
        if snapshot is None:
            raise HTTPException(status_code=404, detail="Character snapshot not found")
    else:
        snapshot = await store.snapshot_before_episode(
            series_id, original.get("episode_number")
        )
    brief = EpisodeBrief.model_validate(original.get("brief") or {})
    base_title = original.get("title") or brief.title_hint or "Untitled episode"
    brief.title_hint = f"{base_title} (re-run)"[:120]
    extra: dict[str, Any] = {}
    note = f"re-run of {episode_id} from the current cast"
    if snapshot is not None:
        extra["character_bible_override"] = snapshot["data"]
        note = f"re-run of {episode_id} from the cast at {_snapshot_label(snapshot)}"
    launched = await _launch_episode(
        request, series_id=series_id, brief=brief, extra_state=extra, note=note, keys=keys
    )
    return {**launched, "rerun_of": episode_id, "snapshot_id": snapshot["id"] if snapshot else None}


# --------------------------------------------------------------------- misc
@router.get("/episodes/{episode_id}/links")
async def episode_links(request: Request, episode_id: str) -> dict[str, Any]:
    await _require_episode(request, episode_id)
    return {
        "outline": artifact_url(episode_id, "outline"),
        "script": artifact_url(episode_id, "script"),
        "polished_script": artifact_url(episode_id, "polished-script"),
        "audio": artifact_url(episode_id, "audio"),
        "narration": artifact_url(episode_id, "narration"),
        "sfx_plan": artifact_url(episode_id, "sfx-plan"),
        "sfx_manifest": artifact_url(episode_id, "sfx-manifest"),
        "video": artifact_url(episode_id, "video"),
        "package": artifact_url(episode_id, "package"),
    }
