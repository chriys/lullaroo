"""Graph nodes: each one wraps an agent with persistence, logging and gates.

Human approval gates use LangGraph's ``interrupt``.  A node returns a small,
serialisable payload; the API surfaces it, and the run resumes with
``Command(resume={action, content?, notes?})``.
"""

from __future__ import annotations

import asyncio
from typing import Any

from langgraph.types import interrupt

from agents import (
    animation_composer,
    character_keeper,
    continuity_checker,
    engagement_optimizer,
    episode_plotter,
    outline_critic,
    quality_critic,
    script_writer,
    series_architect,
    style_voice_adapter,
)
from agents.base import AgentContext
from core.logging import get_logger
from core.utils import now_iso, word_count
from graph.runtime import Runtime
from graph.state import EpisodeState
from memory.models import (
    CharacterBible,
    ContinuityReport,
    CriticReport,
    EpisodeBrief,
    EpisodeManifest,
    Outline,
    OutlineReview,
    SeriesBible,
    TTSScript,
)
from tools.images import SceneImage, create_title_card
from tools.package import build_package

logger = get_logger("lullaroo.graph")

TERMINAL_STATUSES = {"completed", "rejected", "failed", "cancelled"}
DEFAULT_REGEN_OUTLINE = (
    "Rebuild the outline around one irreversible decision. Sharpen the first thirty "
    "seconds and make the cliffhanger re-read an earlier kindness as strategy."
)
DEFAULT_REGEN_SCRIPT = (
    "The episode is competent but inert. Cut the explanation, put the leads in a scene "
    "where both cannot get what they want, and land the cliffhanger on a physical action."
)


# --------------------------------------------------------------------- helpers
def log(node: str, message: str, level: str = "info", **data: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "ts": now_iso(),
        "node": node,
        "level": level,
        "message": message,
    }
    if data:
        entry["data"] = data
    logger.info("[%s] %s", node, message)
    return entry


def _approval(gate: str, decision: dict[str, Any]) -> dict[str, Any]:
    return {
        "gate": gate,
        "action": decision.get("action", "approve"),
        "notes": decision.get("notes", ""),
        "at": now_iso(),
    }


def _decision(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _brief(state: EpisodeState) -> EpisodeBrief:
    return EpisodeBrief.model_validate(state["brief"])


SERIES_METADATA_FIELDS = (
    "engine_id",
    "audience",
    "platform",
    "format",
    "season_question",
    "episode_loop",
    "tropes",
    "visual_signature",
    "voice_signature",
    "content_notes",
    "target_length_minutes",
    "season_length",
    "release_cadence",
    "heat",
    "tension",
    "humor",
)


def _series_id(state: EpisodeState) -> str:
    return state.get("series_id") or "salt-house"


def _series(state: EpisodeState) -> SeriesBible:
    return SeriesBible.model_validate(state.get("series_bible") or {})


def _preserve_series_metadata(updated: SeriesBible, current: SeriesBible) -> SeriesBible:
    """Do not let an architect pass wipe the series' showrunner settings."""
    for field in SERIES_METADATA_FIELDS:
        if field not in updated.model_fields_set:
            setattr(updated, field, getattr(current, field))
    return updated


def _characters(state: EpisodeState) -> CharacterBible:
    return CharacterBible.model_validate(state.get("character_bible") or {})


def _outline(state: EpisodeState) -> Outline:
    return Outline.model_validate(state["selected_outline"])


def _agent_ctx(rt: Runtime) -> AgentContext:
    return AgentContext(settings=rt.settings, llm=rt.llm)


def render_outline(outline: Outline) -> str:
    beats = "\n\n".join(
        f"### {beat.index}. {beat.title} · ~{beat.approx_minutes:g} min\n"
        f"{beat.summary}\n\n_{beat.purpose or 'beat'}_"
        for beat in outline.beats
    )
    threads_in = ", ".join(outline.threads_planted) or "—"
    threads_out = ", ".join(outline.threads_resolved) or "—"
    return f"""# {outline.title}

*{outline.logline}*

**Hook.** {outline.hook}

**Cold open.** {outline.cold_open}

## Beats

{beats}

## Cliffhanger

{outline.cliffhanger}

**Threads planted.** {threads_in}

**Threads resolved.** {threads_out}

**Runtime.** ~{outline.estimated_runtime_minutes:g} minutes
"""


def _episode_id(state: EpisodeState) -> str:
    return state["episode_id"]


# ---------------------------------------------------------------------- early
async def prepare(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    brief = _brief(state)
    series_id = _series_id(state)
    series = await rt.store.get_series_bible(series_id)
    characters = await rt.store.get_character_bible(series_id)
    history = await rt.store.recent_history(4, series_id=series_id)
    engine = "demo engine" if rt.settings.is_demo else rt.settings.llm_name
    return {
        "series_id": series_id,
        "series_bible": series.model_dump(),
        "character_bible": characters.model_dump(),
        "history": history,
        "outline_iteration": 0,
        "script_iteration": 0,
        "title": state.get("title") or brief.title_hint or "Untitled Episode",
        "status": "running",
        "stage": "architecture",
        "media_notes": [],
        "logs": [
            log(
                "prepare",
                f"Room open · \"{series.title}\" · {len(history)} prior episode(s) in memory · {engine}",
            )
        ],
    }


async def architect(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    brief = _brief(state)
    current = _series(state)
    updated = await series_architect.run(
        _agent_ctx(rt), brief=brief, bible=current, history=state.get("history", [])
    )
    updated = _preserve_series_metadata(updated, current)
    saved = await rt.store.save_series_bible(_series_id(state), updated)
    return {
        "series_bible": saved.model_dump(),
        "status": "running",
        "stage": "plot",
        "logs": [
            log(
                "series_architect",
                f"Series bible locked · \"{saved.title}\" · "
                f"{len(saved.world_rules)} world rules · {len(saved.season_arc)} arc beats",
            )
        ],
    }


async def plotter(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    brief = _brief(state)
    characters = _characters(state)
    feedback = state.get("outline_feedback", "")
    iteration = int(state.get("outline_iteration", 0)) + 1
    previous: Outline | None = None
    if feedback and state.get("selected_outline"):
        try:
            previous = _outline(state)
        except Exception:
            previous = None
    result = await episode_plotter.run(
        _agent_ctx(rt),
        brief=brief,
        series=_series(state),
        characters=characters,
        history=state.get("history", []),
        iteration=iteration,
        feedback=feedback,
        count=rt.settings.outline_candidates,
        previous_outline=previous,
    )
    candidates = result.candidates[: rt.settings.outline_candidates]
    rt.artifacts.write_json(
        _episode_id(state),
        "outline_candidates.json",
        [candidate.model_dump() for candidate in candidates],
    )
    titles = " · ".join(f"\"{candidate.title}\"" for candidate in candidates)
    level = "warn" if feedback else "info"
    message = (
        f"Outline pass {iteration} · {len(candidates)} candidate(s): {titles}"
        + (" · applying revision notes" if feedback else "")
    )
    return {
        "outline_candidates": [candidate.model_dump() for candidate in candidates],
        "outline_iteration": iteration,
        "outline_feedback": "",
        "outline_review": {},
        "status": "running",
        "stage": "outline_critic",
        "logs": [log("episode_plotter", message, level)],
    }


async def critic_outline(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    candidates = state.get("outline_candidates") or []
    if not candidates:
        raise RuntimeError("Outline critic received no candidates")
    outlines = [Outline.model_validate(candidate) for candidate in candidates]
    iteration = int(state.get("outline_iteration", 1))
    review: OutlineReview = await outline_critic.run(
        _agent_ctx(rt),
        brief=_brief(state),
        series=_series(state),
        candidates=outlines,
        iteration=iteration,
    )
    winner_index = min(max(review.winner_index, 0), len(outlines) - 1)
    best = outlines[winner_index]
    scores = {score.candidate_index: score for score in review.scores}
    best_score = scores.get(winner_index).overall if winner_index in scores else 0.0
    if not review.scores:
        best_score = 0.0
    markdown = render_outline(best)
    episode_id = _episode_id(state)
    rt.artifacts.write_text(episode_id, "outline.md", markdown)
    rt.artifacts.write_json(episode_id, "outline_review.json", review.model_dump())
    below_bar = best_score < rt.settings.outline_score_threshold
    exhausted = iteration >= rt.settings.max_outline_iterations
    feedback = review.feedback if (below_bar and not exhausted) else ""
    level = "warn" if below_bar else "info"
    detail = (
        f"Outline scored {best_score:g}/10 · \"{best.title}\""
        + (" · below the bar, notes returning to the plotter" if feedback else "")
    )
    return {
        "selected_outline": best.model_dump(),
        "outline_markdown": markdown,
        "outline_review": review.model_dump(),
        "outline_feedback": feedback,
        "title": best.title,
        "status": "running",
        "stage": "outline_critic",
        "logs": [log("outline_critic", detail, level)],
    }


async def outline_gate(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    review = state.get("outline_review") or {}
    scores = review.get("scores") or []
    score = max((float(item.get("overall", 0)) for item in scores), default=0.0)
    payload = {
        "gate": "outline",
        "eyebrow": "Gate 01",
        "title": "Outline review",
        "headline": f"\"{state.get('title', 'Untitled')}\" scored {score:g}/10",
        "note": "Approve the spine, edit it inline, or send it back for another pass.",
        "score": score,
        "actions": ["approve", "edit", "regenerate", "reject"],
    }
    decision = _decision(interrupt(payload))
    action = decision.get("action") or "approve"
    notes = (decision.get("notes") or "").strip()
    updates: dict[str, Any] = {
        "gate_decision": action,
        "approvals": [_approval("outline", decision)],
        "status": "running",
        "stage": "characters",
    }
    messages: list[dict[str, Any]] = []
    if action == "edit":
        content = (decision.get("content") or "").strip()
        if content:
            updates["outline_markdown"] = content
            updates["outline_edited"] = True
            rt.artifacts.write_text(_episode_id(state), "outline.md", content + "\n")
        messages.append(log("outline_gate", "Outline approved with human edits", "human"))
    elif action == "regenerate":
        updates["outline_feedback"] = notes or DEFAULT_REGEN_OUTLINE
        updates["outline_iteration"] = 0
        updates["outline_edited"] = False
        updates["stage"] = "outline_critic"
        messages.append(log("outline_gate", "Outline sent back for another pass", "human"))
    elif action == "reject":
        updates["status"] = "rejected"
        updates["stage"] = "complete"
        messages.append(log("outline_gate", "Episode rejected at outline gate", "human"))
    else:
        messages.append(log("outline_gate", f"Outline approved · {score:g}/10", "human"))
    if notes and action in {"approve", "edit"}:
        messages.append(log("outline_gate", f"Director's note: {notes}", "human"))
    updates["logs"] = messages
    return updates


# --------------------------------------------------------------------- script
async def character_bible(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    characters = await character_keeper.run(
        _agent_ctx(rt),
        brief=_brief(state),
        series=_series(state),
        characters=_characters(state),
        outline_markdown=state.get("outline_markdown", ""),
    )
    saved = await rt.store.save_character_bible(_series_id(state), characters)
    voices = [character.voice for character in saved.characters]
    duplicate = len(voices) != len(set(voices))
    message = f"Cast locked · {len(saved.characters)} character(s) with speaking roles"
    if duplicate:
        message += " · voice collision flagged to the audio director"
    return {
        "character_bible": saved.model_dump(),
        "status": "running",
        "stage": "script",
        "logs": [log("character_bible", message, "warn" if duplicate else "info")],
    }


async def writer(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    brief = _brief(state)
    outline = _outline(state)
    feedback = state.get("script_feedback", "")
    previous = state.get("script", "") if feedback else ""
    iteration = int(state.get("script_iteration", 0)) + 1
    script = await script_writer.run(
        _agent_ctx(rt),
        brief=brief,
        series=_series(state),
        characters=_characters(state),
        outline=outline,
        outline_markdown=state.get("outline_markdown", ""),
        feedback=feedback,
        previous_script=previous,
    )
    words = word_count(script)
    rt.artifacts.write_text(_episode_id(state), "script.md", script)
    message = (
        f"Draft {iteration} complete · {words} words "
        f"(target {brief.target_words}) · {len(script.splitlines())} lines"
    )
    return {
        "script": script,
        "word_count": words,
        "script_iteration": iteration,
        "script_feedback": "",
        "status": "running",
        "stage": "continuity",
        "logs": [log("script_writer", message, "warn" if feedback else "info")],
    }


async def continuity(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    report = await continuity_checker.run(
        _agent_ctx(rt),
        brief=_brief(state),
        series=_series(state),
        characters=_characters(state),
        history=state.get("history", []),
        outline=_outline(state),
        script=state.get("script", ""),
    )
    rt.artifacts.write_json(_episode_id(state), "continuity.json", report.model_dump())
    high = sum(1 for issue in report.issues if issue.severity == "high")
    medium = sum(1 for issue in report.issues if issue.severity == "medium")
    message = (
        f"Continuity {'cleared' if report.passed else 'flagged'} · "
        f"{high} high / {medium} medium issue(s)"
    )
    return {
        "continuity_report": report.model_dump(),
        "status": "running",
        "stage": "engagement",
        "logs": [
            log("continuity_checker", message, "info" if report.passed else "warn"),
            *(
                [log("continuity_checker", report.summary)]
                if report.summary
                else []
            ),
        ],
    }


async def engagement(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    report = ContinuityReport.model_validate(state.get("continuity_report") or {"passed": True})
    polished = await engagement_optimizer.run(
        _agent_ctx(rt),
        brief=_brief(state),
        outline=_outline(state),
        script=state.get("script", ""),
        continuity=report,
    )
    rt.artifacts.write_text(_episode_id(state), "polished_script.md", polished)
    return {
        "polished_script": polished,
        "word_count": word_count(polished),
        "status": "running",
        "stage": "quality",
        "logs": [
            log(
                "engagement_optimizer",
                f"Retention pass applied · {word_count(polished)} spoken words",
            )
        ],
    }


async def quality(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    report: CriticReport = await quality_critic.run(
        _agent_ctx(rt),
        brief=_brief(state),
        series=_series(state),
        outline=_outline(state),
        script=state.get("polished_script", ""),
    )
    passed = report.passed and report.overall >= rt.settings.script_score_threshold
    report.passed = passed
    iteration = int(state.get("script_iteration", 1))
    exhausted = iteration >= rt.settings.max_script_iterations
    feedback = ""
    if not passed and not exhausted:
        feedback = report.feedback or "; ".join(report.improvements) or DEFAULT_REGEN_SCRIPT
    rt.artifacts.write_json(_episode_id(state), "critic.json", report.model_dump())
    message = (
        f"QC {'passed' if passed else 'blocked'} · {report.overall:g}/10 "
        f"(pass {report.pacing:g}, tension {report.tension:g}, cliffhanger {report.cliffhanger:g})"
    )
    if not passed and feedback:
        message += " · rewrite notes sent to the writer"
    return {
        "qc_report": report.model_dump(),
        "qc_score": report.overall,
        "script_feedback": feedback,
        "status": "running",
        "stage": "quality",
        "logs": [log("quality_critic", message, "info" if passed else "warn")],
    }


async def script_gate(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    report = state.get("qc_report") or {}
    score = float(report.get("overall", state.get("qc_score", 0)) or 0)
    words = state.get("word_count") or word_count(state.get("polished_script", ""))
    payload = {
        "gate": "script",
        "eyebrow": "Gate 02",
        "title": "Polished script review",
        "headline": f"{score:g}/10 · {words} spoken words",
        "note": "Read it cold. Approve, edit inline, or send it back for a rewrite.",
        "score": score,
        "actions": ["approve", "edit", "regenerate", "reject"],
    }
    decision = _decision(interrupt(payload))
    action = decision.get("action") or "approve"
    notes = (decision.get("notes") or "").strip()
    updates: dict[str, Any] = {
        "gate_decision": action,
        "approvals": [_approval("script", decision)],
        "status": "running",
        "stage": "voice",
    }
    messages: list[dict[str, Any]] = []
    if action == "edit":
        content = (decision.get("content") or "").strip()
        if content:
            polished = content.rstrip() + "\n"
            updates["polished_script"] = polished
            updates["word_count"] = word_count(polished)
            rt.artifacts.write_text(_episode_id(state), "polished_script.md", polished)
        messages.append(log("script_gate", "Script approved with human edits", "human"))
    elif action == "regenerate":
        updates["script_feedback"] = notes or DEFAULT_REGEN_SCRIPT
        updates["script_iteration"] = 0
        updates["stage"] = "script"
        messages.append(log("script_gate", "Script sent back for a rewrite", "human"))
    elif action == "reject":
        updates["status"] = "rejected"
        updates["stage"] = "complete"
        messages.append(log("script_gate", "Episode rejected at script gate", "human"))
    else:
        messages.append(log("script_gate", f"Script approved · {score:g}/10", "human"))
    if notes and action in {"approve", "edit"}:
        messages.append(log("script_gate", f"Director's note: {notes}", "human"))
    updates["logs"] = messages
    return updates


# ------------------------------------------------------------------ production
async def voice(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    tts = await style_voice_adapter.run(
        _agent_ctx(rt),
        brief=_brief(state),
        series=_series(state),
        characters=_characters(state),
        script=state.get("polished_script", ""),
        delivery_notes=state.get("media_feedback", ""),
    )
    rt.artifacts.write_json(_episode_id(state), "tts_script.json", tts.model_dump())
    minutes = sum(len(segment.text.split()) for segment in tts.segments) / 150
    return {
        "tts_script": tts.model_dump(),
        "media_feedback": "",
        "status": "running",
        "stage": "audio",
        "logs": [
            log(
                "style_voice_adapter",
                f"Voice script ready · {len(tts.segments)} segments · ~{minutes:.1f} min spoken",
            )
        ],
    }


async def production(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    tts = TTSScript.model_validate(state["tts_script"])
    episode_dir = rt.artifacts.episode_dir(_episode_id(state))
    result = await rt.tts.synthesize(
        title=state.get("title", "Episode"),
        segments=tts.segments,
        episode_dir=episode_dir,
    )
    audio_relative = rt.artifacts.relative(_episode_id(state), result.audio_path)
    rt.artifacts.write_json(
        _episode_id(state), "audio/timings.json", result.segments
    )
    notes = [result.note] if result.note else []
    message = (
        f"Narration rendered · {result.duration / 60:.1f} min · "
        f"{len(result.segments)} timed segments"
        + (" · " + result.note if result.note else "")
    )
    return {
        "audio_path": audio_relative,
        "audio_duration": result.duration,
        "tts_segments": result.segments,
        "narration_available": result.narration,
        "media_notes": notes,
        "status": "running",
        "stage": "animation",
        "logs": [
            log(
                "production_adapter",
                message,
                "warn" if result.note else "info",
            )
        ],
    }


async def animation(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    brief = _brief(state)
    series = _series(state)
    outline = _outline(state)
    plan = await animation_composer.run(
        _agent_ctx(rt),
        brief=brief,
        series=series,
        characters=_characters(state),
        outline=outline,
        script=state.get("polished_script", ""),
        max_scenes=rt.settings.max_scenes,
        feedback=state.get("visual_feedback", ""),
    )
    episode_dir = rt.artifacts.episode_dir(_episode_id(state))
    rt.artifacts.write_json(_episode_id(state), "scene_plan.json", plan.model_dump())

    image_result = await rt.images.generate(
        scenes=plan.scenes,
        mood=f"{brief.formula} {brief.tone}",
        episode_dir=episode_dir,
    )
    card_path = await asyncio.to_thread(
        create_title_card,
        series_title=series.title,
        episode_title=outline.title,
        tone=brief.tone,
        mood=f"{brief.formula} {brief.tone}",
        out_path=episode_dir / "images" / "title-card.jpg",
    )

    render_images: list[SceneImage] = []
    images_payload: list[dict[str, Any]] = []
    if card_path is not None:
        render_images.append(
            SceneImage(
                id=0,
                title="Title card",
                prompt="",
                motion="zoom_in",
                path=card_path,
                weight=0.32,
            )
        )
        images_payload.append(
            {
                "id": 0,
                "title": "Title card",
                "path": rt.artifacts.relative(_episode_id(state), card_path),
                "motion": "zoom_in",
                "weight": 0.32,
                "prompt": "",
            }
        )
    for image in image_result.images:
        render_images.append(image)
        images_payload.append(
            {
                "id": image.id,
                "title": image.title,
                "path": rt.artifacts.relative(_episode_id(state), image.path),
                "motion": image.motion,
                "weight": 1.0,
                "prompt": image.prompt,
            }
        )

    audio_absolute = rt.artifacts.resolve(_episode_id(state), state["audio_path"])
    video_path = episode_dir / "video" / "episode.mp4"
    rendered = await rt.video.render(
        images=render_images,
        audio_path=audio_absolute,
        out_path=video_path,
    )
    video_relative = rt.artifacts.relative(_episode_id(state), rendered.path)
    thumbnail = images_payload[0]["path"] if images_payload else ""
    rt.artifacts.write_json(_episode_id(state), "images.json", images_payload)

    notes: list[str] = []
    if image_result.note:
        notes.append(image_result.note)
    if card_path is None:
        notes.append("No serif title font was available; the title card was skipped.")
    if rendered.note:
        notes.append(rendered.note)

    return {
        "scene_plan": plan.model_dump(),
        "images": images_payload,
        "video_path": video_relative,
        "thumbnail_path": thumbnail,
        "visual_feedback": "",
        "media_notes": notes,
        "status": "running",
        "stage": "media_review",
        "logs": [
            log(
                "animation_composer",
                f"{len(render_images)} frames cut · {rendered.duration / 60:.1f} min video · "
                f"{rt.settings.video_width}×{rt.settings.video_height} Ken Burns",
            )
        ],
    }


async def media_gate(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    payload = {
        "gate": "media",
        "eyebrow": "Gate 03",
        "title": "Picture & sound review",
        "headline": (
            f"{float(state.get('audio_duration', 0)) / 60:.1f} min audio · "
            f"{len(state.get('images') or [])} frames"
        ),
        "note": "Listen once. Approve, cut new visuals, rebuild the audio, or revise the script.",
        "actions": ["approve", "regenerate_visuals", "regenerate_audio", "revise", "reject"],
    }
    decision = _decision(interrupt(payload))
    action = decision.get("action") or "approve"
    notes = (decision.get("notes") or "").strip()
    updates: dict[str, Any] = {
        "gate_decision": action,
        "approvals": [_approval("media", decision)],
        "status": "running",
        "stage": "packaging",
    }
    messages: list[dict[str, Any]] = []
    if action == "regenerate_visuals":
        updates["visual_feedback"] = notes or (
            "Same story, different visual language. Push the palette and the intimacy."
        )
        updates["stage"] = "animation"
        messages.append(log("media_gate", "Visuals sent back for a new pass", "human"))
    elif action == "regenerate_audio":
        updates["media_feedback"] = notes
        updates["stage"] = "voice"
        messages.append(log("media_gate", "Narration queued for regeneration", "human"))
    elif action == "revise":
        updates["script_feedback"] = notes or DEFAULT_REGEN_SCRIPT
        updates["script_iteration"] = 0
        updates["stage"] = "script"
        messages.append(log("media_gate", "Picture cut rejected; revising the script", "human"))
    elif action == "reject":
        updates["status"] = "rejected"
        updates["stage"] = "complete"
        messages.append(log("media_gate", "Episode rejected at media gate", "human"))
    else:
        messages.append(log("media_gate", "Audio and picture approved", "human"))
    if notes and action in {"approve", "regenerate_visuals", "regenerate_audio"}:
        messages.append(log("media_gate", f"Director's note: {notes}", "human"))
    updates["logs"] = messages
    return updates


async def packager(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    episode_id = _episode_id(state)
    brief = _brief(state)
    series = _series(state)
    outline = _outline(state)
    characters = await rt.store.get_character_bible(_series_id(state))
    series_now = await rt.store.get_series_bible(_series_id(state))
    rt.artifacts.write_json(episode_id, "package/bibles/series_bible.json", series_now.model_dump())
    rt.artifacts.write_json(
        episode_id, "package/bibles/character_bible.json", characters.model_dump()
    )
    manifest = EpisodeManifest(
        episode_id=episode_id,
        series_id=_series_id(state),
        episode_number=state.get("episode_number"),
        title=outline.title,
        series_title=series.title,
        logline=outline.logline,
        genre=brief.formula,
        tone=brief.tone,
        created_at=now_iso(),
        duration_seconds=float(state.get("audio_duration", 0)),
        word_count=int(state.get("word_count", 0)),
        engine={
            "llm": rt.settings.llm_name if not rt.settings.is_demo else "demo",
            "tts": rt.settings.tts_model if rt.settings.tts_available else "timed-silence",
            "images": rt.settings.image_model if rt.settings.images_available else "procedural",
            "video": "ffmpeg-kenburns",
        },
    )
    episode_dir = rt.artifacts.episode_dir(episode_id)
    package = await asyncio.to_thread(
        build_package, episode_dir=episode_dir, manifest=manifest
    )
    return {
        "package": package,
        "status": "running",
        "stage": "final_review",
        "logs": [
            log(
                "packager",
                f"Package assembled · {package['size_bytes'] / 1e6:.1f} MB · "
                f"{len(package['files'])} deliverables",
            )
        ],
    }


async def final_gate(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    package = state.get("package") or {}
    payload = {
        "gate": "final",
        "eyebrow": "Gate 04",
        "title": "Final approval",
        "headline": f"{float(state.get('audio_duration', 0)) / 60:.1f} min · ready to ship",
        "note": "The package is built. Approve to add this episode to canon and history.",
        "actions": ["approve", "revise", "reject"],
    }
    decision = _decision(interrupt(payload))
    action = decision.get("action") or "approve"
    notes = (decision.get("notes") or "").strip()
    updates: dict[str, Any] = {
        "gate_decision": action,
        "approvals": [_approval("final", decision)],
        "status": "running",
        "stage": "final_review",
    }
    messages: list[dict[str, Any]] = []
    if action == "reject":
        updates["status"] = "rejected"
        updates["stage"] = "complete"
        messages.append(log("final_gate", "Episode rejected at final gate", "human"))
    elif action == "revise":
        updates["script_feedback"] = notes or DEFAULT_REGEN_SCRIPT
        updates["script_iteration"] = 0
        updates["stage"] = "script"
        messages.append(log("final_gate", "Final gate returned the episode to script", "human"))
    else:
        messages.append(
            log(
                "final_gate",
                f"Final approval given · {package.get('size_bytes', 0) / 1e6:.1f} MB package",
                "human",
            )
        )
    if notes and action == "approve":
        messages.append(log("final_gate", f"Director's note: {notes}", "human"))
    updates["logs"] = messages
    return updates


async def finalize(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    outline = _outline(state)
    series = await rt.store.get_series_bible(_series_id(state))
    entry = f"{outline.title} — {outline.cliffhanger}"
    if entry not in series.continuity_ledger:
        series.continuity_ledger.append(entry)
    await rt.store.save_series_bible(_series_id(state), series)
    return {
        "series_bible": series.model_dump(),
        "title": outline.title,
        "status": "completed",
        "stage": "complete",
        "logs": [
            log(
                "finalize",
                f"Episode shipped to canon · ledger now holds {len(series.continuity_ledger)} entr"
                f"{'y' if len(series.continuity_ledger) == 1 else 'ies'}",
            )
        ],
    }


async def cancelled(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    return {
        "status": "rejected",
        "stage": "complete",
        "logs": [log("studio", "Episode closed without shipping", "human")],
    }
