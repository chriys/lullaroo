"""Language versions: the same episode script, spoken in another language.

A version belongs to its episode.  It translates the approved script line by
line, voices it with the same narrator, and mixes in the sound effects the
episode already has.  The original script and audio are never touched.
"""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from typing import Any

from agents import script_translator, style_voice_adapter
from agents.base import AgentContext
from core.keys import UserKeys
from core.language import language, language_scope
from core.llm import LLMError
from core.logging import get_logger
from core.provider_errors import ProviderError
from core.voices import normalize_provider, provider_label
from graph.runtime import Runtime
from memory.models import CharacterBible, EpisodeBrief, SeriesBible, SFXAsset
from tools.mixer import mix_episode
from tools.sfx_plan import build_plan

logger = get_logger("lullaroo.versions")


class VersionConflict(RuntimeError):
    """This version cannot be made right now."""


def version_dir(code: str) -> str:
    return f"versions/{code}"


def script_hash(script: str) -> str:
    return hashlib.sha256(script.encode("utf-8")).hexdigest()[:16]


def episode_script(values: dict[str, Any]) -> str:
    return str(values.get("polished_script") or values.get("script") or "")


def episode_language(values: dict[str, Any]) -> str:
    """The language this episode was written in (the series' may change later)."""
    return language((values.get("series_bible") or {}).get("language") or "en").id


class VersionManager:
    def __init__(self, graph: Any, runtime: Runtime) -> None:
        self.graph = graph
        self.runtime = runtime
        self._tasks: dict[tuple[str, str], asyncio.Task] = {}
        self._starting: set[tuple[str, str]] = set()
        self._semaphore = asyncio.Semaphore(runtime.settings.max_concurrent_runs)

    async def values(self, episode_id: str) -> dict[str, Any]:
        snapshot = await self.graph.aget_state({"configurable": {"thread_id": episode_id}})
        return dict(snapshot.values or {})

    def is_running(self, episode_id: str, code: str) -> bool:
        key = (episode_id, code)
        task = self._tasks.get(key)
        return key in self._starting or bool(task and not task.done())

    async def start(self, episode_id: str, code: str, keys: UserKeys | None = None) -> None:
        target = language(code)
        values = await self.values(episode_id)
        if not episode_script(values).strip():
            raise VersionConflict("This episode has no script to translate yet.")
        if episode_language(values) == target.id:
            raise VersionConflict(f"This episode is already in {target.label}.")
        key = (episode_id, target.id)
        if self.is_running(*key):
            raise VersionConflict(f"The {target.label} version is already being made.")
        # Reserved before the next await, so two clicks start one job.
        self._starting.add(key)
        try:
            await self.runtime.store.save_episode_version(
                episode_id, target.id, status="queued", error=""
            )
            task = asyncio.create_task(
                self._drive(episode_id, target.id, values, keys),
                name=f"lullaroo:{episode_id}:{target.id}",
            )
            self._tasks[key] = task
        finally:
            self._starting.discard(key)

        def cleanup(done: asyncio.Task) -> None:
            if self._tasks.get(key) is done:
                self._tasks.pop(key, None)

        task.add_done_callback(cleanup)

    async def start_requested(
        self, episode_id: str, values: dict[str, Any], keys: UserKeys | None = None
    ) -> None:
        """The versions asked for in the brief, once the episode has shipped."""
        for code in (values.get("brief") or {}).get("also_languages") or []:
            try:
                await self.start(episode_id, code, keys)
            except VersionConflict as exc:
                logger.info("version skipped episode=%s %s: %s", episode_id, code, exc)

    async def shutdown(self) -> None:
        tasks = [task for task in self._tasks.values() if not task.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    # ---------------------------------------------------------------- internal
    async def _drive(
        self, episode_id: str, code: str, values: dict[str, Any], keys: UserKeys | None
    ) -> None:
        runtime = self.runtime.with_keys(keys)
        redact = keys.redact if keys else (lambda text: text)
        try:
            async with self._semaphore:
                with language_scope(code):
                    await self._make(runtime, episode_id, code, values)
        except asyncio.CancelledError:
            raise  # shutdown: the next boot marks the version as interrupted
        except Exception as exc:  # noqa: BLE001 - shown on the episode page
            logger.exception("version failed episode=%s language=%s", episode_id, code)
            text = (
                str(exc)
                if isinstance(exc, (ProviderError, LLMError))
                else f"{type(exc).__name__}: {exc}"
            )
            await self.runtime.store.save_episode_version(
                episode_id, code, status="failed", error=redact(text)[:1000]
            )
        finally:
            if runtime is not self.runtime:
                await runtime.aclose_keyed()

    async def _make(self, rt: Runtime, episode_id: str, code: str, values: dict[str, Any]) -> None:
        store, files, folder = self.runtime.store, rt.artifacts, version_dir(code)
        ctx = AgentContext(settings=rt.settings, llm=rt.llm)
        # Older briefs may hold a length today's limits refuse; it plays no part here.
        brief = EpisodeBrief.model_validate({**values["brief"], "target_length_minutes": 15})
        series = SeriesBible.model_validate(values.get("series_bible") or {})
        characters = CharacterBible.model_validate(values.get("character_bible") or {})
        script = episode_script(values)
        source = script_hash(script)

        # 1. Translate — reused on a retry, so only the missing work is paid for.
        known = await store.get_episode_version(episode_id, code) or {}
        data = known.get("data") or {}
        if data.get("source_hash") == source and files.exists(episode_id, f"{folder}/script.md"):
            spoken_script = files.read_text(episode_id, f"{folder}/script.md")
        else:
            await store.save_episode_version(episode_id, code, status="translating")
            result = await script_translator.run(
                ctx,
                script=script,
                logline=str((values.get("selected_outline") or {}).get("logline") or ""),
                characters=characters,
                target=code,
            )
            spoken_script = result.script
            files.write_text(episode_id, f"{folder}/script.md", spoken_script)
            data = {"title": result.title, "logline": result.logline, "source_hash": source}
            await store.save_episode_version(episode_id, code, data=data)

        # 2. Voice it with the episode's own narrator and style.
        provider = normalize_provider(
            values.get("tts_provider") or brief.tts_provider, rt.settings.resolved_tts_provider
        )
        if not rt.settings.tts_provider_available(provider):
            note = f"No {provider_label(provider)} key: the script is translated, not voiced."
            await store.save_episode_version(
                episode_id, code, status="ready", data={**data, "note": note}
            )
            return
        await store.save_episode_version(episode_id, code, status="voicing")
        voices = dict(values.get("voice_cast") or brief.voice_cast)
        tts = await style_voice_adapter.run(
            ctx,
            brief=brief,
            series=series.model_copy(update={"language": code}),
            characters=characters,
            script=spoken_script,
            provider=provider,
            voice_map=voices,
            narrator_voice=voices.get("NARRATOR"),
            single_narrator=True,
        )
        rendered = await rt.tts.synthesize(
            title=data["title"],
            segments=tts.segments,
            episode_dir=files.resolve(episode_id, folder),
            provider=provider,
            single_narrator=True,
            narration_style_id=brief.narration_style,
            # Respellings are written for the original language's voice.
            pronunciations={},
            language=code,
        )

        # 3. The episode's own sound effects, at their place in the new track.
        audio, duration, mixed = rendered.audio_path, rendered.duration, 0
        if values.get("sfx_available") and values.get("sfx_assets"):
            await store.save_episode_version(episode_id, code, status="mixing")
            audio, duration, mixed = await self._mix(
                rt, episode_id, folder, values, spoken_script, series, brief, rendered
            )
        await store.save_episode_version(
            episode_id,
            code,
            status="ready",
            data={
                **data,
                "audio_path": files.relative(episode_id, audio),
                "duration": duration,
                "segments": rendered.segments,
                "note": rendered.note or "",
                "sfx_count": mixed,
            },
        )
        logger.info("version ready episode=%s language=%s %.0fs", episode_id, code, duration)

    async def _mix(
        self,
        rt: Runtime,
        episode_id: str,
        folder: str,
        values: dict[str, Any],
        spoken_script: str,
        series: SeriesBible,
        brief: EpisodeBrief,
        rendered: Any,
    ) -> tuple[Path, float, int]:
        """The narration with the original cues; the plain narration if that fails."""
        plain = (rendered.audio_path, rendered.duration, 0)
        settings = rt.settings
        plan = build_plan(
            spoken_script,
            rendered.segments,
            series_voice_signature=series.voice_signature,
            genre=series.genre or brief.formula,
            tone=brief.tone or series.tone,
            max_one_shots=settings.sfx_max_one_shots,
            max_ambience_beds=settings.sfx_max_ambience_beds,
            ambience_seconds=settings.sfx_ambience_seconds,
            one_shot_max_seconds=settings.sfx_one_shot_max_seconds,
            gain_one_shot_db=settings.sfx_gain_one_shot_db,
            gain_ambience_db=settings.sfx_gain_ambience_db,
            prompt_max_chars=settings.sfx_prompt_max_chars,
        )
        cues, assets = reuse_assets(
            plan.cues, values.get("sfx_cues") or [], values.get("sfx_assets") or []
        )
        if not cues:
            return plain
        out = rt.artifacts.resolve(episode_id, f"{folder}/audio/mix.mp3")
        try:
            mixed = await mix_episode(
                narration_path=rendered.narration_path or rendered.audio_path,
                cues=cues,
                assets=assets,
                out_path=out,
                episode_dir=rt.artifacts.episode_dir(episode_id),
                loudness_lufs=settings.sfx_mix_loudness_lufs,
                true_peak_db=settings.sfx_mix_true_peak_db,
                bitrate=settings.sfx_mix_bitrate,
            )
        except Exception as exc:  # noqa: BLE001 - a bad mix must not lose the narration
            logger.warning("version mix failed, narration kept: %s", exc)
            return plain
        return out, mixed.duration, mixed.cue_count


def reuse_assets(
    cues: list[Any], original_cues: list[dict[str, Any]], assets: list[dict[str, Any]]
) -> tuple[list[Any], list[SFXAsset]]:
    """Pair the new timings with sounds already generated for the episode.

    Sound cues and scene markers are the same lines in both scripts, so a cue
    is recognised by its kind, scene and text.
    """
    by_id = {item.get("cue_id"): item for item in assets if isinstance(item, dict)}
    pool: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for cue in original_cues:
        asset = by_id.get(cue.get("id"))
        if asset:
            key = (cue.get("kind"), cue.get("scene"), cue.get("source_line"))
            pool.setdefault(key, []).append(asset)
    kept, matched = [], []
    for cue in cues:
        found = pool.get((cue.kind, cue.scene, cue.source_line))
        if not found:
            continue
        kept.append(cue)
        matched.append(SFXAsset.model_validate({**found.pop(0), "cue_id": cue.id}))
    return kept, matched
