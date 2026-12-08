"""Background graph execution, checkpoint-aware resume, and DB mirroring."""

from __future__ import annotations

import asyncio
from typing import Any

from langgraph.types import Command

from core.llm import usage_scope
from core.logging import get_logger
from core.utils import now_iso
from graph.runtime import Runtime
from graph.state import EpisodeState

logger = get_logger("lullaroo.runner")

TERMINAL_STATUSES = {"completed", "rejected", "failed", "cancelled"}
RECURSION_LIMIT = 150


class RunConflict(RuntimeError):
    """Raised when a run is already active or the checkpoint is not resumable."""


class RunManager:
    def __init__(self, graph: Any, runtime: Runtime) -> None:
        self.graph = graph
        self.runtime = runtime
        self._tasks: dict[str, asyncio.Task] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._log_counts: dict[str, int] = {}
        self._semaphore = asyncio.Semaphore(runtime.settings.max_concurrent_runs)

    # ------------------------------------------------------------- public API
    def is_running(self, episode_id: str) -> bool:
        task = self._tasks.get(episode_id)
        return bool(task and not task.done())

    def config(self, episode_id: str) -> dict[str, Any]:
        return {
            "configurable": {"thread_id": episode_id},
            "recursion_limit": RECURSION_LIMIT,
        }

    def _lock(self, episode_id: str) -> asyncio.Lock:
        return self._locks.setdefault(episode_id, asyncio.Lock())

    async def start(self, episode_id: str, initial_state: EpisodeState) -> None:
        async with self._lock(episode_id):
            if self.is_running(episode_id):
                raise RunConflict("This episode is already running")
            await self.runtime.store.update_episode(
                episode_id, status="running", stage="prepare", gate=None, error=""
            )
            self._spawn(episode_id, initial_state)

    async def resume(self, episode_id: str, decision: dict[str, Any]) -> None:
        async with self._lock(episode_id):
            if self.is_running(episode_id):
                raise RunConflict("This episode is already running")
            snapshot = await self.graph.aget_state(self.config(episode_id))
            if not snapshot.interrupts:
                raise RunConflict("This episode is not waiting for a review")
            await self.runtime.store.update_episode(
                episode_id, status="running", gate=None, error=""
            )
            self._spawn(episode_id, Command(resume=decision))

    async def continue_run(self, episode_id: str) -> None:
        async with self._lock(episode_id):
            if self.is_running(episode_id):
                raise RunConflict("This episode is already running")
            snapshot = await self.graph.aget_state(self.config(episode_id))
            if snapshot.interrupts:
                raise RunConflict("This episode is waiting for a human review")
            if not snapshot.next:
                raise RunConflict("There is no paused run to continue")
            await self.runtime.store.update_episode(
                episode_id, status="running", gate=None, error=""
            )
            self._spawn(episode_id, None)

    async def cancel(self, episode_id: str) -> None:
        task = self._tasks.get(episode_id)
        if task and not task.done():
            task.cancel()
        await self.runtime.store.update_episode(
            episode_id, status="cancelled", gate=None, stage="complete"
        )
        await self.runtime.store.add_events(
            episode_id,
            [
                {
                    "ts": now_iso(),
                    "node": "studio",
                    "level": "human",
                    "message": "Run cancelled by the director",
                }
            ],
        )

    async def shutdown(self) -> None:
        tasks = [task for task in self._tasks.values() if not task.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    # ---------------------------------------------------------------- internal
    def _spawn(self, episode_id: str, graph_input: Any) -> None:
        task = asyncio.create_task(
            self._drive(episode_id, graph_input), name=f"lullaroo:{episode_id}"
        )
        self._tasks[episode_id] = task

        def _cleanup(_: asyncio.Task, key: str = episode_id) -> None:
            if self._tasks.get(key) is task:
                self._tasks.pop(key, None)

        task.add_done_callback(_cleanup)

    async def _drive(self, episode_id: str, graph_input: Any) -> None:
        config = self.config(episode_id)
        async with self._semaphore:
            with usage_scope(episode_id):
                try:
                    async for values in self.graph.astream(
                        graph_input, config, stream_mode="values"
                    ):
                        await self._persist(episode_id, values)
                    await self._settle(episode_id)
                except asyncio.CancelledError:
                    # The cancel endpoint has already written the terminal state;
                    # on server shutdown we leave the row as running so the next
                    # boot can mark it interrupted and offer a resume.
                    logger.info("run cancelled episode=%s", episode_id)
                    raise
                except Exception as exc:  # noqa: BLE001 - surface to the UI
                    logger.exception("run failed episode=%s", episode_id)
                    message = f"{type(exc).__name__}: {exc}"
                    await self.runtime.store.add_events(
                        episode_id,
                        [
                            {
                                "ts": now_iso(),
                                "node": "system",
                                "level": "error",
                                "message": message[:1800],
                            }
                        ],
                    )
                    await self.runtime.store.update_episode(
                        episode_id,
                        status="failed",
                        stage="failed",
                        error=message[:2000],
                        gate=None,
                    )
                finally:
                    try:
                        await self._store_usage(episode_id)
                    except Exception:  # noqa: BLE001 - never mask the real error
                        logger.debug("could not persist usage for %s", episode_id)

    async def _persist(self, episode_id: str, values: dict[str, Any]) -> None:
        if not values:
            return
        values = {key: value for key, value in values.items() if not key.startswith("__")}
        await self._persist_logs(episode_id, values.get("logs") or [])

        updates: dict[str, Any] = {"status": "running"}
        if values.get("stage"):
            updates["stage"] = values["stage"]
        outline = values.get("selected_outline") or {}
        if isinstance(outline, dict) and outline.get("title"):
            updates["title"] = outline["title"]
            updates["outline_title"] = outline["title"]
            updates["logline"] = outline.get("logline", "")
            updates["cliffhanger"] = outline.get("cliffhanger", "")
        elif values.get("title"):
            updates["title"] = values["title"]
        brief = values.get("brief") or {}
        if isinstance(brief, dict):
            updates["genre"] = brief.get("formula", "")
            updates["tone"] = brief.get("tone", "")
        if values.get("word_count"):
            updates["word_count"] = values["word_count"]
        if values.get("audio_path"):
            updates["audio_path"] = values["audio_path"]
        if values.get("video_path"):
            updates["video_path"] = values["video_path"]
        if values.get("thumbnail_path"):
            updates["thumbnail_path"] = values["thumbnail_path"]
        if values.get("audio_duration"):
            updates["duration_seconds"] = values["audio_duration"]
        score = values.get("qc_score")
        if not score:
            review = values.get("outline_review") or {}
            scores = review.get("scores") or []
            score = max((float(item.get("overall", 0)) for item in scores), default=None)
        if score:
            updates["score"] = float(score)
        await self.runtime.store.update_episode(episode_id, **updates)

    async def _persist_logs(self, episode_id: str, logs: list[dict[str, Any]]) -> None:
        stored = self._log_counts.get(episode_id)
        if stored is None:
            stored = await self.runtime.store.count_events(episode_id)
        if len(logs) < stored:
            stored = 0
        if len(logs) > stored:
            await self.runtime.store.add_events(episode_id, logs[stored:])
        self._log_counts[episode_id] = max(stored, len(logs))

    async def _settle(self, episode_id: str) -> None:
        snapshot = await self.graph.aget_state(self.config(episode_id))
        values = dict(snapshot.values or {})
        interrupts = list(snapshot.interrupts or [])
        if interrupts:
            payload = interrupts[0].value
            gate = payload.get("gate") if isinstance(payload, dict) else None
            await self.runtime.store.update_episode(
                episode_id,
                status="awaiting_review",
                gate=gate,
                stage=values.get("stage"),
            )
            logger.info("episode=%s paused at gate=%s", episode_id, gate)
        elif snapshot.next:
            await self.runtime.store.update_episode(
                episode_id, status="interrupted", gate=None
            )
            logger.warning("episode=%s stopped without an interrupt", episode_id)
        else:
            status = values.get("status") or "completed"
            if status not in TERMINAL_STATUSES:
                status = "interrupted"
            await self.runtime.store.update_episode(
                episode_id, status=status, gate=None
            )
            logger.info("episode=%s settled status=%s", episode_id, status)
        await self._store_usage(episode_id)

    async def _store_usage(self, episode_id: str) -> None:
        usage = self.runtime.llm.usage_for(episode_id)
        if usage.get("calls"):
            await self.runtime.store.update_episode(episode_id, usage=usage)
