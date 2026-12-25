"""Serialize a persisted episode + its graph checkpoint for the studio UI.

The API deliberately exposes one rich ``EpisodeSummary`` shape.  The same
payload is returned by ``GET /episodes/{id}`` and streamed over SSE, so the
frontend only needs a single decoder and can render the control room from any
point in time — even after a server restart.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from urllib.parse import quote

from api.genres import get_genre
from core.language import language
from core.logging import get_logger
from core.voices import (
    narration_style,
    normalize_provider,
    provider_env,
    provider_label,
    provider_model,
    voice_label,
    voice_name,
)
from graph.runtime import Runtime

logger = get_logger("lullaroo.summary")

TERMINAL_STATUSES = {"completed", "rejected", "failed", "cancelled"}
ACTIVE_STATUSES = {"queued", "running", "awaiting_review", "interrupted"}


def artifact_url(episode_id: str, key: str) -> str:
    return f"/api/episodes/{episode_id}/artifacts/{key}"


def image_url(episode_id: str, relative_path: str) -> str:
    name = Path(relative_path).name
    return f"/api/episodes/{episode_id}/images/{name}"


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _sfx_summary(
    values: dict[str, Any], episode_id: str
) -> tuple[dict[str, Any] | None, str | None]:
    manifest = _as_dict(values.get("sfx_manifest"))
    plan = _as_dict(values.get("sfx_plan"))
    cues = [item for item in plan.get("cues") or [] if isinstance(item, dict)]
    assets = {
        item.get("cue_id"): item
        for item in values.get("sfx_assets") or []
        if isinstance(item, dict)
    }
    narration_relative = str(values.get("narration_path") or "")
    narration_url = (
        artifact_url(episode_id, "narration") if narration_relative else None
    )
    if not manifest and not cues:
        return None, narration_url

    take = int(values.get("sfx_take") or 0)
    ready: list[dict[str, Any]] = []
    for cue in cues:
        asset = assets.get(cue.get("id"))
        if not asset:
            continue
        ready.append(
            {
                "id": cue.get("id"),
                "prompt": (
                    cue.get("source_line")
                    or cue.get("prompt")
                    or asset.get("prompt")
                    or ""
                ),
                "kind": cue.get("kind") or asset.get("kind") or "one_shot",
                "start": cue.get("start_s") or 0.0,
                "duration": asset.get("duration_s") or cue.get("duration_s") or 0.0,
                "url": (
                    f"/api/episodes/{episode_id}/sfx/"
                    f"{cue.get('id')}.wav?v={take}"
                ),
            }
        )
    notes = list(manifest.get("notes") or [])
    if not ready and not manifest.get("available"):
        quiet = any(
            "disabled" in note.lower() or "no sfx cues" in note.lower()
            for note in notes
        )
        if quiet:
            return None, narration_url

    payload = {
        "available": bool(manifest.get("available")) and bool(ready),
        "model": manifest.get("model") or "",
        "count": len(ready),
        "take": take,
        "cues": ready,
        "notes": notes,
        "attribution": manifest.get("attribution") or "Powered by Stability AI",
        "license": manifest.get("license") or "Stability AI Community License",
        "plan_url": artifact_url(episode_id, "sfx-plan"),
        "manifest_url": artifact_url(episode_id, "sfx-manifest"),
    }
    return payload, narration_url


def _snapshot_config(episode_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": episode_id}}


def _fingerprint(payload: dict[str, Any]) -> str:
    material = {
        "status": payload.get("status"),
        "stage": payload.get("stage"),
        "gate": payload.get("gate"),
        "headline": (payload.get("review") or {}).get("headline"),
        "logs": len(payload.get("logs") or []),
        "approvals": len(payload.get("approvals") or []),
        "script": len(payload.get("script") or ""),
        "outline": len(payload.get("outline_markdown") or ""),
        "audio": payload.get("audio_url"),
        "narration": payload.get("narration_url"),
        "sfx": (payload.get("sfx") or {}).get("count"),
        "sfx_available": (payload.get("sfx") or {}).get("available"),
        "sfx_take": (payload.get("sfx") or {}).get("take"),
        "video": payload.get("video_url"),
        "cover": payload.get("cover_url"),
        "package": (payload.get("package") or {}).get("zip_url"),
        "score": payload.get("score"),
        "duration": payload.get("duration_seconds"),
        "updated_at": payload.get("updated_at"),
    }
    encoded = json.dumps(material, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha1(encoded).hexdigest()[:16]


def version_payload(episode_id: str, row: dict[str, Any], source_hash: str) -> dict[str, Any]:
    """One language version of an episode, as the listening page shows it."""
    code = row["language"]
    data = row.get("data") or {}
    base = f"/api/episodes/{episode_id}/versions/{code}"
    # The timestamp changes the address when a version is made again.
    stamp = quote(str(row.get("updated_at") or ""))
    return {
        "language": code,
        "label": language(code).label,
        "status": row["status"],
        "error": row.get("error") or "",
        "title": data.get("title") or "",
        "logline": data.get("logline") or "",
        "duration": data.get("duration"),
        "note": data.get("note") or "",
        "sfx_count": data.get("sfx_count") or 0,
        "timeline": _timeline(data.get("segments") or []),
        "audio_url": f"{base}/audio?v={stamp}" if data.get("audio_path") else None,
        "script_url": f"{base}/script?v={stamp}" if data.get("source_hash") else None,
        # The original script was rewritten after this version was made.
        "outdated": bool(data.get("source_hash")) and data["source_hash"] != source_hash,
    }


def episode_card(
    row: dict[str, Any],
    series: dict[str, Any] | None = None,
    also_in: list[str] | None = None,
) -> dict[str, Any]:
    """Lightweight row for the library grid."""
    episode_id = row["id"]
    thumbnail = row.get("thumbnail_path") or ""
    bible = (series or {}).get("bible") or {}
    return {
        "id": episode_id,
        "series_id": row.get("series_id"),
        "series_slug": (series or {}).get("slug"),
        "series_title": bible.get("title") or "",
        "episode_number": row.get("episode_number"),
        "title": row.get("outline_title") or row.get("title") or "Untitled episode",
        "status": row.get("status"),
        "stage": row.get("stage"),
        "gate": row.get("gate"),
        "logline": row.get("logline") or "",
        "genre": row.get("genre") or "",
        "tone": row.get("tone") or "",
        "score": row.get("score"),
        "duration_seconds": row.get("duration_seconds"),
        "word_count": row.get("word_count"),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
        "cover_url": image_url(episode_id, thumbnail) if thumbnail else None,
        "audio_url": artifact_url(episode_id, "audio") if row.get("audio_path") else None,
        "video_url": artifact_url(episode_id, "video") if row.get("video_path") else None,
        "brief": row.get("brief") or {},
        "also_in": also_in or [],
    }


def series_card(
    record: dict[str, Any],
    *,
    counts: dict[str, int] | None = None,
    cast_count: int = 0,
    cover_url: str | None = None,
) -> dict[str, Any]:
    """Public series shape used by the shelf and the production room."""
    bible = record.get("bible") or {}
    engine = get_genre(str(bible.get("engine_id") or ""))
    counts = counts or {}
    return {
        "id": record.get("id"),
        "slug": record.get("slug"),
        "status": record.get("status") or "active",
        "title": bible.get("title") or "Untitled series",
        "logline": bible.get("logline") or "",
        "language": bible.get("language") or "en",
        "narrator_voices": bible.get("narrator_voices") or {},
        "also_languages": bible.get("also_languages") or [],
        "translated_from": bible.get("translated_from") or "",
        "premise": bible.get("premise") or "",
        "genre": bible.get("genre") or "",
        "tone": bible.get("tone") or "",
        "rating": bible.get("rating") or "PG-13",
        "engine_id": bible.get("engine_id") or "custom",
        "engine_name": (engine or {}).get("name")
        or ("Own story" if bible.get("source_story") else "Custom engine"),
        "audience": bible.get("audience") or "Gen Z · 18–24",
        "platform": bible.get("platform") or "Serialized audio drama",
        "format": bible.get("format") or "Daily audio drama",
        "season_question": bible.get("season_question") or "",
        "episode_loop": bible.get("episode_loop") or "",
        "cliffhanger_style": (engine or {}).get("cliffhanger_style") or "",
        "tropes": bible.get("tropes") or [],
        "visual_signature": bible.get("visual_signature") or "",
        "voice_signature": bible.get("voice_signature") or "",
        "content_notes": bible.get("content_notes") or "",
        "target_length_minutes": bible.get("target_length_minutes") or 15,
        "season_length": bible.get("season_length") or 8,
        "release_cadence": bible.get("release_cadence") or "daily",
        "heat": bible.get("heat", 3),
        "tension": bible.get("tension", 4),
        "humor": bible.get("humor", 1),
        "season_arc": bible.get("season_arc") or [],
        "world_rules": bible.get("world_rules") or [],
        "motifs": bible.get("motifs") or [],
        "continuity_ledger": bible.get("continuity_ledger") or [],
        "episode_count": int(counts.get("total", 0)),
        "completed_count": int(counts.get("completed", 0)),
        "active_count": sum(
            int(counts.get(key, 0))
            for key in ("queued", "running", "awaiting_review", "interrupted")
        ),
        "cast_count": cast_count,
        "cover_url": cover_url,
        "created_at": record.get("created_at"),
        "updated_at": record.get("updated_at"),
    }


def _clean_logs(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for entry in entries[-400:]:
        if not isinstance(entry, dict):
            continue
        cleaned.append(
            {
                "ts": entry.get("ts") or "",
                "node": entry.get("node") or "studio",
                "level": entry.get("level") or "info",
                "message": str(entry.get("message") or ""),
            }
        )
    return cleaned


def _timeline(segments: list[Any]) -> list[dict[str, Any]]:
    """Who speaks when, measured on the rendered track (for the transcript)."""
    lines: list[dict[str, Any]] = []
    for item in segments:
        if not isinstance(item, dict) or item.get("start") is None:
            continue
        if item.get("kind") == "announce":
            continue  # the narrator naming a speaker is not a script line
        lines.append(
            {
                "speaker": str(item.get("speaker") or "NARRATOR"),
                "text": str(item.get("text") or ""),
                "start": float(item.get("start") or 0),
                "end": float(item.get("end") or item.get("start") or 0),
            }
        )
    return lines


def _cast_summary(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cast: dict[str, dict[str, Any]] = {}
    for segment in segments:
        if not isinstance(segment, dict):
            continue
        speaker = str(segment.get("speaker") or "NARRATOR")
        entry = cast.setdefault(
            speaker,
            {"speaker": speaker, "voice": segment.get("voice") or "", "lines": 0},
        )
        entry["lines"] += 1
    return sorted(cast.values(), key=lambda item: (-item["lines"], item["speaker"]))


async def build_summary(
    runtime: Runtime,
    graph: Any,
    episode_id: str,
) -> dict[str, Any]:
    row = await runtime.store.get_episode(episode_id)
    if row is None:
        raise KeyError(episode_id)

    snapshot = None
    try:
        snapshot = await graph.aget_state(_snapshot_config(episode_id))
    except Exception:  # noqa: BLE001 - checkpoint may not exist yet
        logger.debug("no checkpoint yet for %s", episode_id, exc_info=True)

    values = dict(getattr(snapshot, "values", None) or {})
    interrupts = list(getattr(snapshot, "interrupts", None) or [])
    pending = None
    if interrupts:
        candidate = interrupts[0].value
        pending = candidate if isinstance(candidate, dict) else None
    has_next = bool(getattr(snapshot, "next", None))

    row_status = row.get("status") or "queued"
    if pending and row_status != "running":
        status = "awaiting_review"
    elif row_status == "running":
        status = "running"
    elif row_status in TERMINAL_STATUSES or row_status == "interrupted":
        status = row_status
    elif pending:
        status = "awaiting_review"
    elif has_next:
        status = "running"
    else:
        status = row_status

    review = pending if status == "awaiting_review" else None
    gate = (review or {}).get("gate")

    def exists(relative: str) -> bool:
        return bool(relative) and runtime.artifacts.exists(episode_id, relative)

    def media_url(relative: str, key: str) -> str | None:
        return artifact_url(episode_id, key) if exists(relative) else None

    selected = _as_dict(values.get("selected_outline"))
    title = (
        selected.get("title")
        or row.get("outline_title")
        or row.get("title")
        or "Untitled episode"
    )

    brief = _as_dict(values.get("brief")) or _as_dict(row.get("brief"))
    outline_review = _as_dict(values.get("outline_review"))
    scores = [item for item in outline_review.get("scores") or [] if isinstance(item, dict)]
    qc = _as_dict(values.get("qc_report"))
    continuity = _as_dict(values.get("continuity_report"))

    script = values.get("polished_script") or values.get("script") or ""
    raw_script = values.get("script") or ""
    if raw_script == script:
        raw_script = ""

    images: list[dict[str, Any]] = []
    for item in values.get("images") or []:
        if not isinstance(item, dict) or not item.get("path"):
            continue
        relative = str(item["path"])
        if not exists(relative):
            continue
        images.append(
            {
                "id": item.get("id"),
                "title": item.get("title") or "",
                "motion": item.get("motion") or "zoom_in",
                "prompt": item.get("prompt") or "",
                "url": image_url(episode_id, relative),
            }
        )

    thumbnail = values.get("thumbnail_path") or row.get("thumbnail_path") or ""
    cover_url = image_url(episode_id, thumbnail) if exists(str(thumbnail)) else None
    if cover_url is None and images:
        cover_url = images[0]["url"]

    audio_relative = values.get("audio_path") or row.get("audio_path") or ""
    video_relative = values.get("video_path") or row.get("video_path") or ""
    audio_url = media_url(str(audio_relative), "audio")
    video_url = media_url(str(video_relative), "video")

    package = dict(values.get("package") or {})
    if not package and exists("package/episode.zip"):
        try:
            package = {"size_bytes": runtime.artifacts.resolve(episode_id, "package/episode.zip").stat().st_size}
        except OSError:
            package = {}
    if package:
        package["zip_url"] = artifact_url(episode_id, "package") if exists("package/episode.zip") else None
        package["manifest_url"] = (
            artifact_url(episode_id, "manifest") if exists("package/manifest.json") else None
        )
        manifest = _as_dict(values.get("package"))
        package.setdefault("files", manifest.get("files") or [])

    provider = normalize_provider(
        values.get("tts_provider") or brief.get("tts_provider"),
        runtime.settings.resolved_tts_provider,
    )
    tts_script = _as_dict(values.get("tts_script"))
    segments = [item for item in tts_script.get("segments") or [] if isinstance(item, dict)]
    narration_note = str(values.get("narration_note") or "")
    if not narration_note:
        # Checkpoints written before ``narration_note`` existed still carry the
        # render failure in the media notes; surface it for the booth warning.
        for note in values.get("media_notes") or []:
            text = str(note)
            lowered = text.lower()
            if "narration" in lowered and ("silence" in lowered or "tts" in lowered):
                narration_note = text
                break
    tts = None
    if segments:
        cast = _cast_summary(segments)
        for member in cast:
            member["voice_label"] = voice_label(provider, str(member.get("voice") or ""))
        tts = {
            "title": tts_script.get("title") or title,
            "segment_count": len(segments),
            "cast": cast,
            "voices": sorted(
                {
                    voice_name(provider, str(item.get("voice") or ""))
                    for item in segments
                    if item.get("voice")
                }
            ),
            "provider": provider,
            "provider_label": provider_label(provider),
            "provider_env": provider_env(provider),
            "provider_available": runtime.settings.tts_provider_available(provider),
            "model": values.get("tts_model") or provider_model(provider, runtime.settings),
            "single_narrator": bool(brief.get("single_narrator")),
            "narration_style": narration_style(brief.get("narration_style")).id,
            "narration_style_label": narration_style(brief.get("narration_style")).label,
            "note": narration_note,
            "timeline": _timeline(values.get("tts_segments") or []),
        }

    logs = values.get("logs") or []
    if not logs:
        logs = await runtime.store.list_events(episode_id)
    logs = _clean_logs(list(logs))

    score = values.get("qc_score") or row.get("score")
    if not score and scores:
        score = max((float(item.get("overall") or 0) for item in scores), default=None)

    series_id = row.get("series_id") or "salt-house"
    series_record = await runtime.store.get_series(series_id)
    series_bible = (values.get("series_bible") or {}) if isinstance(
        values.get("series_bible"), dict
    ) else {}
    series_title = series_bible.get("title") or ((series_record or {}).get("bible") or {}).get(
        "title"
    ) or ""
    if not series_title:
        try:
            series_title = (await runtime.store.get_series_bible(series_id)).title
        except Exception:  # noqa: BLE001 - the UI can live without it
            series_title = ""

    usage = row.get("usage") or runtime.llm.usage_for(episode_id)
    sfx, narration_url = _sfx_summary(values, episode_id)
    if narration_url and not exists("audio/narration.mp3"):
        narration_url = None

    payload: dict[str, Any] = {
        "id": episode_id,
        "series_id": series_id,
        "series_slug": (series_record or {}).get("slug"),
        "series_title": series_title or "",
        "episode_number": row.get("episode_number"),
        "status": status,
        "stage": values.get("stage") or row.get("stage") or "waiting",
        "gate": gate,
        "review": review,
        "brief": brief,
        "genre": row.get("genre") or brief.get("formula") or "",
        "tone": row.get("tone") or brief.get("tone") or "",
        "logline": selected.get("logline") or row.get("logline") or "",
        "cliffhanger": selected.get("cliffhanger") or row.get("cliffhanger") or "",
        "score": float(score) if score else None,
        "duration_seconds": values.get("audio_duration") or row.get("duration_seconds"),
        "word_count": values.get("word_count") or row.get("word_count"),
        "outline": selected or None,
        "outline_markdown": values.get("outline_markdown") or "",
        "outline_scores": scores,
        "outline_iteration": values.get("outline_iteration"),
        "outline_edited": bool(values.get("outline_edited")),
        "script": script,
        "raw_script": raw_script,
        "continuity": continuity or None,
        "qc": qc or None,
        "tts": tts,
        "images": images,
        "audio_url": audio_url,
        "narration_url": narration_url,
        "audio_duration": values.get("audio_duration") or row.get("duration_seconds"),
        "narration_available": values.get("narration_available"),
        "sfx": sfx,
        "video_url": video_url,
        "cover_url": cover_url,
        "package": package or None,
        "logs": logs,
        "approvals": values.get("approvals") or [],
        "media_notes": values.get("media_notes") or [],
        "error": row.get("error") or values.get("error") or "",
        "usage": usage or {},
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"),
        # A failed run (e.g. out of credit) restarts from the step that failed.
        "can_resume": status in {"interrupted", "failed"} and has_next,
        "can_cancel": status in {"running", "awaiting_review", "interrupted"},
        "is_terminal": status in TERMINAL_STATUSES,
    }
    payload["fingerprint"] = _fingerprint(payload)
    return payload
