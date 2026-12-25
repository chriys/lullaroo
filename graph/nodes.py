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
    character_chronicler,
    character_keeper,
    continuity_checker,
    engagement_optimizer,
    episode_plotter,
    outline_critic,
    pronunciation_scout,
    quality_critic,
    script_writer,
    series_architect,
    style_voice_adapter,
)
from agents.base import AgentContext
from agents.storytelling import narrator_share
from agents.tts_utils import cast_voice_map
from core.logging import get_logger
from core.utils import now_iso, word_count
from core.voices import narration_style, normalize_provider, provider_label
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
    SFXManifest,
    TTSScript,
)
from tools.images import SceneImage, create_title_card
from tools.mixer import mix_episode
from tools.package import build_package
from tools.sfx_plan import build_plan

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
    "language",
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
    # The director's own choices: an agent never changes these.
    for field in ("narrator_voices", "also_languages", "translated_from", "source_story"):
        setattr(updated, field, getattr(current, field))
    if current.source_story:
        # The arc says which part of the story each episode tells.
        updated.season_arc = list(current.season_arc)
        updated.season_length = current.season_length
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
    override = state.get("character_bible_override")
    characters = (
        CharacterBible.model_validate(override)
        if override
        else await rt.store.get_character_bible(series_id)
    )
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
    # The keeper rewrites the whole bible; the evolution record is the studio's, not its.
    previous = _characters(state).character_map()
    for character in characters.characters:
        if character.id in previous:
            character.history = previous[character.id].history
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
        f"(target {brief.target_words}) · narrator {narrator_share(script):.0%}"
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
                f"Retention pass applied · {word_count(polished)} spoken words · "
                f"narrator {narrator_share(polished):.0%}",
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


async def chronicle(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    characters = _characters(state)
    episode_number = state.get("episode_number")
    evolution = await character_chronicler.run(
        _agent_ctx(rt),
        series=_series(state),
        characters=characters,
        script=state.get("polished_script", ""),
        episode_number=episode_number,
    )
    updated = character_chronicler.apply_evolution(characters, evolution, episode_number)
    series_id = _series_id(state)
    saved = await rt.store.save_character_bible(series_id, updated)
    changes = [change.model_dump() for change in evolution.changes]
    await rt.store.record_character_snapshot(
        series_id,
        saved,
        kind="episode",
        episode_id=_episode_id(state),
        episode_number=episode_number,
        changes=changes,
        note=state.get("title", ""),
    )
    return {
        "character_bible": saved.model_dump(),
        "character_changes": changes,
        "status": "running",
        "stage": "voice",
        "logs": [
            log(
                "character_chronicler",
                f"Character evolution recorded · {len(changes)} of "
                f"{len(saved.characters)} character(s) moved",
            )
        ],
    }


async def pronounce(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    """Suggest respellings for risky words. Never blocks or fails the episode."""
    series_id = _series_id(state)
    try:
        suggestions = await pronunciation_scout.run(
            _agent_ctx(rt),
            series=_series(state),
            characters=_characters(state),
            script=state.get("polished_script", ""),
            skip=await rt.store.pronunciation_skip_keys(series_id),
        )
        added = await rt.store.add_pronunciation_suggestions(
            series_id, [(item.term, item.say_as, item.reason) for item in suggestions]
        )
    except Exception as exc:  # suggestions are a convenience, never a blocker
        logger.warning("pronunciation scout failed: %s", exc)
        message, level = f"Pronunciation scan skipped · {type(exc).__name__}", "warn"
    else:
        terms = ", ".join(entry.term for entry in added)
        message = (
            f"{len(added)} pronunciation suggestion(s) waiting for review · {terms}"
            if added
            else "Pronunciation scan · nothing new to review"
        )
        level = "info"
    return {"stage": "voice", "logs": [log("pronunciation_scout", message, level)]}


# ------------------------------------------------------------------ production
async def voice(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    brief = _brief(state)
    characters = _characters(state)
    provider = normalize_provider(
        brief.tts_provider or rt.settings.resolved_tts_provider,
        rt.settings.resolved_tts_provider,
    )
    single_narrator = bool(brief.single_narrator)
    voice_map = cast_voice_map(
        provider,
        characters,
        brief.voice_cast,
        single_narrator=single_narrator,
    )
    tts = await style_voice_adapter.run(
        _agent_ctx(rt),
        brief=brief,
        series=_series(state),
        characters=characters,
        script=state.get("polished_script", ""),
        delivery_notes=state.get("media_feedback", ""),
        provider=provider,
        voice_map=voice_map,
        narrator_voice=voice_map.get("NARRATOR"),
        single_narrator=single_narrator,
    )
    rt.artifacts.write_json(_episode_id(state), "tts_script.json", tts.model_dump())
    minutes = sum(len(segment.text.split()) for segment in tts.segments) / 150
    return {
        "tts_script": tts.model_dump(),
        "tts_provider": provider,
        "voice_cast": voice_map,
        "media_feedback": "",
        "status": "running",
        "stage": "audio",
        "logs": [
            log(
                "style_voice_adapter",
                f"Voice script ready on {provider_label(provider)} · "
                f"{len(tts.segments)} segments · ~{minutes:.1f} min spoken"
                + (" · single narrator" if single_narrator else "")
                + f" · {narration_style(brief.narration_style).label.lower()} style",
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
        provider=state.get("tts_provider"),
        single_narrator=bool(_brief(state).single_narrator),
        narration_style_id=_brief(state).narration_style,
        pronunciations=await rt.store.pronunciation_map(_series_id(state)),
        language=_series(state).language,
    )
    audio_relative = rt.artifacts.relative(_episode_id(state), result.audio_path)
    narration_source = result.narration_path or result.audio_path
    narration_relative = rt.artifacts.relative(_episode_id(state), narration_source)
    rt.artifacts.write_json(
        _episode_id(state), "audio/timings.json", result.segments
    )
    notes = [result.note] if result.note else []
    message = (
        f"Narration rendered on {provider_label(result.provider)} · "
        f"{result.duration / 60:.1f} min · {len(result.segments)} timed segments"
        + (" · " + result.note if result.note else "")
    )
    return {
        "audio_path": audio_relative,
        "narration_path": narration_relative,
        "audio_duration": result.duration,
        "tts_segments": result.segments,
        "tts_provider": result.provider,
        "tts_model": result.model,
        "narration_available": result.narration,
        "narration_note": result.note,
        "media_notes": notes,
        "status": "running",
        "stage": "sound_design",
        "logs": [
            log(
                "production_adapter",
                message
                + (
                    f" · {result.pronounced} word(s) said per the pronunciation lexicon"
                    if result.pronounced
                    else ""
                ),
                "warn" if result.note else "info",
            )
        ],
    }


async def sound_design(state: EpisodeState, rt: Runtime) -> dict[str, Any]:
    """Plan, generate and mix SFX under the narration.

    Missing sidecar or failed cues never fail the episode: the narration master
    stays in ``audio/episode.mp3`` and the manifest records what was skipped.
    """
    episode_id = _episode_id(state)
    episode_dir = rt.artifacts.episode_dir(episode_id)
    brief = _brief(state)
    series = _series(state)
    take = int(state.get("sfx_take") or 0)
    narration_relative = state.get("narration_path") or state.get("audio_path") or ""
    audio_relative = state.get("audio_path") or narration_relative
    notes: list[str] = []

    plan = build_plan(
        state.get("polished_script") or state.get("script") or "",
        state.get("tts_segments") or [],
        series_voice_signature=series.voice_signature,
        genre=series.genre or brief.formula,
        tone=brief.tone or series.tone,
        model=rt.settings.sfx_model,
        max_one_shots=rt.settings.sfx_max_one_shots,
        max_ambience_beds=rt.settings.sfx_max_ambience_beds,
        ambience_seconds=rt.settings.sfx_ambience_seconds,
        one_shot_max_seconds=rt.settings.sfx_one_shot_max_seconds,
        gain_one_shot_db=rt.settings.sfx_gain_one_shot_db,
        gain_ambience_db=rt.settings.sfx_gain_ambience_db,
        prompt_max_chars=rt.settings.sfx_prompt_max_chars,
        feedback=state.get("sfx_feedback") or "",
        take=take,
    )
    rt.artifacts.write_json(episode_id, "audio/sfx/plan.json", plan.model_dump())
    notes.extend(plan.notes)

    manifest = SFXManifest(
        available=False,
        model=rt.settings.sfx_model,
        generated_at=now_iso(),
        mix_path=audio_relative,
        narration_path=narration_relative,
        loudness_lufs=rt.settings.sfx_mix_loudness_lufs,
        notes=notes,
    )

    if not rt.settings.sfx_available:
        notes.append("SFX sidecar is disabled; the narration master was kept.")
        manifest.notes = notes
        rt.artifacts.write_json(
            episode_id, "audio/sfx/manifest.json", manifest.model_dump()
        )
        return {
            "sfx_plan": plan.model_dump(),
            "sfx_cues": [cue.model_dump() for cue in plan.cues],
            "sfx_assets": [],
            "sfx_manifest": manifest.model_dump(),
            "sfx_available": False,
            "audio_mix_path": "",
            "media_notes": [],
            "status": "running",
            "stage": "animation",
            "logs": [
                log(
                    "sound_design",
                    f"{len(plan.cues)} cue(s) planned · SFX sidecar disabled",
                    "warn" if plan.cues else "info",
                )
            ],
        }

    if not plan.cues:
        manifest.notes = notes
        rt.artifacts.write_json(
            episode_id, "audio/sfx/manifest.json", manifest.model_dump()
        )
        return {
            "sfx_plan": plan.model_dump(),
            "sfx_cues": [],
            "sfx_assets": [],
            "sfx_manifest": manifest.model_dump(),
            "sfx_available": False,
            "audio_mix_path": "",
            "media_notes": [],
            "status": "running",
            "stage": "animation",
            "logs": [log("sound_design", "No SFX cues were planned")],
        }

    batch = await rt.sfx.generate_many(plan.cues, episode_dir)
    notes.extend(batch.notes)
    if not narration_relative:
        notes.append("No narration track was available; SFX was not mixed.")
        manifest.notes = notes
        rt.artifacts.write_json(
            episode_id, "audio/sfx/manifest.json", manifest.model_dump()
        )
        return {
            "sfx_plan": plan.model_dump(),
            "sfx_cues": [cue.model_dump() for cue in plan.cues],
            "sfx_assets": [],
            "sfx_manifest": manifest.model_dump(),
            "sfx_available": False,
            "audio_mix_path": "",
            "media_notes": notes,
            "status": "running",
            "stage": "animation",
            "logs": [log("sound_design", "SFX planned but no narration exists", "warn")],
        }

    narration_absolute = rt.artifacts.resolve(episode_id, narration_relative)
    final_path = episode_dir / "audio" / "episode.mp3"
    temp_path = episode_dir / "audio" / ".episode-mix.tmp.mp3"
    mix_relative = audio_relative
    mixed_duration = float(state.get("audio_duration") or 0.0)
    mixed_count = 0
    try:
        mixed = await mix_episode(
            narration_path=narration_absolute,
            cues=plan.cues,
            assets=batch.assets,
            out_path=temp_path,
            episode_dir=episode_dir,
            loudness_lufs=rt.settings.sfx_mix_loudness_lufs,
            true_peak_db=rt.settings.sfx_mix_true_peak_db,
            bitrate=rt.settings.sfx_mix_bitrate,
        )
        temp_path.replace(final_path)
        mix_relative = rt.artifacts.relative(episode_id, final_path)
        mixed_duration = mixed.duration
        mixed_count = mixed.cue_count
    except Exception as exc:  # noqa: BLE001 - a bad mix must not kill the episode
        logger.exception("SFX mix failed for %s", episode_id)
        temp_path.unlink(missing_ok=True)
        notes.append(f"SFX mix failed; the narration master was kept ({exc}).")

    available = bool(batch.assets) and mixed_count > 0
    if not available:
        notes.append("No SFX assets were mixed; the narration master was kept.")
        mix_relative = audio_relative

    manifest = SFXManifest(
        available=available,
        model=rt.settings.sfx_model,
        generated_at=now_iso(),
        mix_path=mix_relative,
        narration_path=narration_relative,
        loudness_lufs=rt.settings.sfx_mix_loudness_lufs,
        assets=batch.assets,
        skipped=batch.skipped,
        notes=notes,
    )
    rt.artifacts.write_json(
        episode_id, "audio/sfx/manifest.json", manifest.model_dump()
    )
    if available:
        rt.artifacts.write_text(
            episode_id,
            "NOTICE.txt",
            "This episode uses Stable Audio 3, licensed under the Stability AI "
            "Community License. Copyright © Stability AI Ltd. All Rights Reserved.\n"
            "Powered by Stability AI. License: https://stability.ai/license\n",
        )
    message = (
        f"Sound design · {len(batch.assets)}/{len(plan.cues)} cue(s) · "
        f"mix {mixed_duration / 60:.1f} min"
    )
    if batch.skipped:
        message += f" · {len(batch.skipped)} skipped"
    return {
        "sfx_plan": plan.model_dump(),
        "sfx_cues": [cue.model_dump() for cue in plan.cues],
        "sfx_assets": [asset.model_dump() for asset in batch.assets],
        "sfx_manifest": manifest.model_dump(),
        "sfx_available": available,
        "audio_path": mix_relative,
        "audio_mix_path": mix_relative,
        "audio_duration": mixed_duration,
        "sfx_feedback": "",
        "media_notes": notes,
        "status": "running",
        "stage": "animation",
        "logs": [
            log(
                "sound_design",
                message,
                "warn" if batch.skipped else "info",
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
        "note": (
            "Listen once. Approve, cut new visuals, rebuild the narration, "
            "regenerate sound, or revise the script."
        ),
        "actions": [
            "approve",
            "regenerate_visuals",
            "regenerate_audio",
            "regenerate_sound",
            "revise",
            "reject",
        ],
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
    elif action == "regenerate_sound":
        updates["sfx_feedback"] = notes
        updates["sfx_take"] = int(state.get("sfx_take") or 0) + 1
        updates["stage"] = "sound_design"
        messages.append(log("media_gate", "Sound design queued for a new pass", "human"))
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
    if notes and action in {
        "approve",
        "regenerate_visuals",
        "regenerate_audio",
        "regenerate_sound",
    }:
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
            "tts": (
                f"{state.get('tts_provider') or rt.settings.resolved_tts_provider} · "
                f"{state.get('tts_model') or rt.settings.tts_model}"
                if state.get("narration_available")
                else "timed-silence"
            ),
            "tts_provider": state.get("tts_provider") or rt.settings.resolved_tts_provider,
            "images": rt.settings.image_model if rt.settings.images_available else "procedural",
            "video": "ffmpeg-kenburns",
            "sfx": (
                f"{state.get('sfx_manifest', {}).get('model') or rt.settings.sfx_model} · "
                f"{len(state.get('sfx_assets') or [])} cues"
                if state.get("sfx_available")
                else "off"
            ),
            "sfx_provider": "stable-audio-3" if state.get("sfx_available") else "",
            "sfx_count": str(len(state.get("sfx_assets") or [])),
            "attribution": (
                "Powered by Stability AI" if state.get("sfx_available") else ""
            ),
        },
    )
    episode_dir = rt.artifacts.episode_dir(episode_id)
    if state.get("sfx_available"):
        rt.artifacts.write_text(
            episode_id,
            "NOTICE.txt",
            "This episode uses Stable Audio 3, licensed under the Stability AI "
            "Community License. Copyright © Stability AI Ltd. All Rights Reserved.\n"
            "Powered by Stability AI. License: https://stability.ai/license\n",
        )
    package = await asyncio.to_thread(
        build_package,
        episode_dir=episode_dir,
        manifest=manifest,
        include_sfx_assets=rt.settings.sfx_package_assets,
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
