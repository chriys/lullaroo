"""HTTP and SSE surface for the studio.

Everything the Next.js frontend needs lives under ``/api``: engine status,
the episode lifecycle, artifact downloads, the two bibles, and a polling SSE
stream that turns any browser tab into a live control room.
"""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse

from agents import concept_strategist
from agents.base import AgentContext
from api.genres import LAST_REVIEWED, get_genre, public_genres
from api.presets import FORMULAS, LENGTH_OPTIONS, TONE_PRESETS
from api.schemas import (
    ConceptIdeasRequest,
    CreateEpisodeRequest,
    CreateSeriesRequest,
    ResumeRequest,
    UpdateSeriesRequest,
)
from api.summary import artifact_url, build_summary, episode_card, image_url, series_card
from core.utils import now_iso, slugify
from core.voices import (
    is_valid_voice,
    provider_label,
    provider_voice_ids,
    public_tts_config,
)
from graph.runner import TERMINAL_STATUSES, RunConflict
from graph.state import EpisodeState
from memory.models import (
    CharacterBible,
    EpisodeBrief,
    SeriesBible,
)
from memory.store import DEFAULT_SERIES_ID

router = APIRouter(prefix="/api")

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


def _manager(request: Request) -> Any:
    return request.app.state.manager


def _graph(request: Request) -> Any:
    return request.app.state.graph


async def _require_episode(request: Request, episode_id: str) -> dict[str, Any]:
    row = await _runtime(request).store.get_episode(episode_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Episode not found")
    return row


async def _require_series(request: Request, series_id: str) -> dict[str, Any]:
    record = await _runtime(request).store.get_series(series_id)
    if record is None:
        record = await _runtime(request).store.find_series_by_slug(series_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Series not found")
    return record


async def _series_cards(
    request: Request, records: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    runtime = _runtime(request)
    records = records if records is not None else await runtime.store.list_series()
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
    runtime = _runtime(request)
    rows = await runtime.store.list_episodes(limit=500)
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
        "engine": {
            "provider": settings.llm_provider,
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
    records = await _runtime(request).store.list_series(include_archived=include_archived)
    cards = await _series_cards(request, records)
    return {"series": cards, "count": len(cards)}


@router.post("/series/ideas")
async def generate_series_ideas(
    request: Request, body: ConceptIdeasRequest
) -> dict[str, Any]:
    runtime = _runtime(request)
    engines: list[dict[str, Any]] = []
    for engine_id in body.engine_ids:
        engine = get_genre(engine_id)
        if engine is None:
            raise HTTPException(status_code=400, detail=f"Unknown genre engine: {engine_id}")
        engines.append(engine)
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


@router.post("/series", status_code=201)
async def create_series(request: Request, body: CreateSeriesRequest) -> dict[str, Any]:
    runtime = _runtime(request)
    concept = body.concept
    bible = concept_strategist.concept_to_bible(concept)
    characters = concept_strategist.concept_to_characters(concept)
    record = await runtime.store.create_series(bible=bible, characters=characters)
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
    }
    patch = {key: value.strip() for key, value in fields.items() if value is not None}
    if patch:
        bible = bible.model_copy(update=patch)
        await runtime.store.save_series_bible(record["id"], bible)
        record = await runtime.store.get_series(record["id"]) or record
    return {"series": await _series_card(request, record)}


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
    return {
        "episodes": [episode_card(row, record) for row in rows],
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
    rows = await runtime.store.list_episodes(
        limit=limit, offset=offset, series_id=series_id
    )
    records = {record["id"]: record for record in await runtime.store.list_series()}
    return {
        "episodes": [episode_card(row, records.get(row.get("series_id") or "")) for row in rows],
        "count": len(rows),
    }


def _clean_voice_cast(provider: str, voice_cast: dict[str, str]) -> dict[str, str]:
    if len(voice_cast) > 64:
        raise HTTPException(status_code=400, detail="Too many voice selections")
    cleaned: dict[str, str] = {}
    for key, value in voice_cast.items():
        speaker = (key or "").strip()
        voice = (value or "").strip()
        if not speaker or not voice:
            continue
        if len(speaker) > 80 or len(voice) > 120:
            raise HTTPException(status_code=400, detail="Voice selection is too long")
        if not is_valid_voice(provider, voice):
            raise HTTPException(
                status_code=400,
                detail=f"Voice '{voice}' is not available on {provider_label(provider)}",
            )
        cleaned[speaker[:80]] = voice
    return cleaned


@router.post("/episodes", status_code=202)
async def create_episode(request: Request, body: CreateEpisodeRequest) -> dict[str, Any]:
    runtime = _runtime(request)
    manager = _manager(request)
    series_id = body.series_id or DEFAULT_SERIES_ID
    series_record = await _require_series(request, series_id)
    series_id = series_record["id"]
    series_bible = await runtime.store.get_series_bible(series_id)
    provider = body.tts_provider or runtime.settings.resolved_tts_provider
    voice_cast = _clean_voice_cast(provider, body.voice_cast)
    brief = EpisodeBrief(
        formula=body.formula.strip(),
        goal=body.goal.strip(),
        target_length_minutes=body.target_length_minutes,
        tone=body.tone.strip(),
        open_threads=[thread.strip() for thread in body.open_threads if thread.strip()],
        title_hint=(body.title_hint or "").strip() or None,
        tts_provider=provider,
        voice_cast=voice_cast,
        single_narrator=body.single_narrator,
    )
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
                ),
            }
        ],
    }
    try:
        await manager.start(episode_id, initial)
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
        await manager.resume(episode_id, decision)
    except RunConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "action": body.action}


@router.post("/episodes/{episode_id}/continue", status_code=202)
async def continue_episode(request: Request, episode_id: str) -> dict[str, Any]:
    await _require_episode(request, episode_id)
    try:
        await _manager(request).continue_run(episode_id)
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
