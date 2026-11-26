"""HTTP and SSE surface for the studio.

Everything the Next.js frontend needs lives under ``/api``: engine status,
the episode lifecycle, artifact downloads, the two bibles, and a polling SSE
stream that turns any browser tab into a live control room.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse

from api.presets import FORMULAS, LENGTH_OPTIONS, TONE_PRESETS
from api.schemas import CreateEpisodeRequest, ResumeRequest
from api.summary import artifact_url, build_summary, episode_card
from core.utils import now_iso, slugify
from graph.runner import TERMINAL_STATUSES, RunConflict
from graph.state import EpisodeState
from memory.models import (
    TTS_VOICES,
    CharacterBible,
    EpisodeBrief,
    SeriesBible,
)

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
        "voices": list(TTS_VOICES),
        "api_url": "/api",
    }


# ------------------------------------------------------------------- episodes
@router.get("/episodes")
async def list_episodes(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    rows = await _runtime(request).store.list_episodes(limit=limit, offset=offset)
    return {"episodes": [episode_card(row) for row in rows], "count": len(rows)}


@router.post("/episodes", status_code=202)
async def create_episode(request: Request, body: CreateEpisodeRequest) -> dict[str, Any]:
    runtime = _runtime(request)
    manager = _manager(request)
    brief = EpisodeBrief(
        formula=body.formula.strip(),
        goal=body.goal.strip(),
        target_length_minutes=body.target_length_minutes,
        tone=body.tone.strip(),
        open_threads=[thread.strip() for thread in body.open_threads if thread.strip()],
        title_hint=(body.title_hint or "").strip() or None,
    )
    episode_id = f"ep-{uuid4().hex[:10]}"
    title = brief.title_hint or "Untitled episode"
    await runtime.store.create_episode(
        episode_id=episode_id,
        title=title,
        brief=brief.model_dump(),
        genre=brief.formula,
        tone=brief.tone,
    )
    initial: EpisodeState = {
        "episode_id": episode_id,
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
                    f"Brief received · {brief.formula} · "
                    f"{brief.target_length_minutes} min target"
                ),
            }
        ],
    }
    try:
        await manager.start(episode_id, initial)
    except RunConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"id": episode_id, "status": "queued", "stream": f"/api/episodes/{episode_id}/stream"}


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
    path = _runtime(request).artifacts.resolve(episode_id, relative)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Artifact is not ready yet")
    filename = None
    if download or always_download:
        base = slugify(row.get("outline_title") or row.get("title") or episode_id) or episode_id
        filename = f"{base}{suffix}"
    return FileResponse(path, media_type=media_type, filename=filename)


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


# -------------------------------------------------------------------- bibles
@router.get("/bibles")
async def get_bibles(request: Request) -> dict[str, Any]:
    runtime = _runtime(request)
    series = await runtime.store.get_series_bible()
    characters = await runtime.store.get_character_bible()
    return {
        "series": series.model_dump(),
        "characters": characters.model_dump(),
    }


@router.get("/bibles/series")
async def get_series_bible(request: Request) -> dict[str, Any]:
    return (await _runtime(request).store.get_series_bible()).model_dump()


@router.put("/bibles/series")
async def put_series_bible(request: Request, body: SeriesBible) -> dict[str, Any]:
    saved = await _runtime(request).store.save_series_bible(body)
    return saved.model_dump()


@router.get("/bibles/characters")
async def get_character_bible(request: Request) -> dict[str, Any]:
    return (await _runtime(request).store.get_character_bible()).model_dump()


@router.put("/bibles/characters")
async def put_character_bible(request: Request, body: CharacterBible) -> dict[str, Any]:
    saved = await _runtime(request).store.save_character_bible(body)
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
        "video": artifact_url(episode_id, "video"),
        "package": artifact_url(episode_id, "package"),
    }
