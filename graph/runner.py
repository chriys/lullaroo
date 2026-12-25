"""Background graph execution, checkpoint-aware resume, and DB mirroring."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from langgraph.types import Command

from core.keys import UserKeys
from core.llm import usage_scope
from core.logging import get_logger
from core.provider_errors import ProviderError
from core.utils import now_iso
from graph.runtime import Runtime
from graph.state import EpisodeState

logger = get_logger("lullaroo.runner")

TERMINAL_STATUSES = {"completed", "rejected", "failed", "cancelled"}
RECURSION_LIMIT = 150


class RunConflict(RuntimeError):
    """Raised when a run is already active or the checkpoint is not resumable."""


class RunManager:
    def __init__(
        self,
        graph: Any,
        runtime: Runtime,
        graph_factory: Callable[[Runtime], Any] | None = None,
        on_completed: Callable[[str, dict[str, Any], UserKeys | None], Awaitable[None]]
        | None = None,
    ) -> None:
        self.graph = graph
        self.runtime = runtime
        # Builds a graph bound to a per-run runtime (the user's own keys).
        self.graph_factory = graph_factory
        # Called once an episode ships (language versions asked for in the brief).
        self.on_completed = on_completed
        self._tasks: dict[str, asyncio.Task] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._log_counts: dict[str, int] = {}
        self._semaphore = asyncio.Semaphore(runtime.settings.max_concurrent_runs)
        self._usage_base: dict[str, dict[str, Any]] = {}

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

    async def start(
        self, episode_id: str, initial_state: EpisodeState, keys: UserKeys | None = None
    ) -> None:
        async with self._lock(episode_id):
            if self.is_running(episode_id):
                raise RunConflict("This episode is already running")
            await self.runtime.store.update_episode(
                episode_id, status="running", stage="prepare", gate=None, error=""
            )
            self._spawn(episode_id, initial_state, keys)

    async def resume(
        self, episode_id: str, decision: dict[str, Any], keys: UserKeys | None = None
    ) -> None:
        async with self._lock(episode_id):
            if self.is_running(episode_id):
                raise RunConflict("This episode is already running")
            snapshot = await self.graph.aget_state(self.config(episode_id))
            if not snapshot.interrupts:
                raise RunConflict("This episode is not waiting for a review")
            await self.runtime.store.update_episode(
                episode_id, status="running", gate=None, error=""
            )
            self._spawn(episode_id, Command(resume=decision), keys)

    async def continue_run(self, episode_id: str, keys: UserKeys | None = None) -> None:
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
            self._spawn(episode_id, None, keys)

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
    def _spawn(self, episode_id: str, graph_input: Any, keys: UserKeys | None = None) -> None:
        task = asyncio.create_task(
            self._drive(episode_id, graph_input, keys), name=f"lullaroo:{episode_id}"
        )
        self._tasks[episode_id] = task

        def _cleanup(_: asyncio.Task, key: str = episode_id) -> None:
            if self._tasks.get(key) is task:
                self._tasks.pop(key, None)

        task.add_done_callback(_cleanup)

    def _bound(self, keys: UserKeys | None) -> tuple[Runtime, Any]:
        """The runtime and graph one run uses; keys stay in memory only."""
        if keys is None:
            return self.runtime, self.graph
        if self.graph_factory is None:
            raise RuntimeError("This run manager cannot run with user keys")
        runtime = self.runtime.with_keys(keys)
        return runtime, self.graph_factory(runtime)

    async def _drive(
        self, episode_id: str, graph_input: Any, keys: UserKeys | None = None
    ) -> None:
        config = self.config(episode_id)
        runtime, graph = self._bound(keys)
        redact = keys.redact if keys else (lambda text: text)
        if runtime is not self.runtime:
            # A fresh gateway counts this run only; add what earlier runs used.
            row = await self.runtime.store.get_episode(episode_id) or {}
            self._usage_base[episode_id] = row.get("usage") or {}
        async with self._semaphore:
            with usage_scope(episode_id):
                try:
                    async for values in graph.astream(
                        graph_input, config, stream_mode="values"
                    ):
                        await self._persist(episode_id, values, redact)
                    values = await self._settle(episode_id, runtime)
                    if self.on_completed and values.get("status") == "completed":
                        await self._announce_completed(episode_id, values, keys)
                except asyncio.CancelledError:
                    # The cancel endpoint has already written the terminal state;
                    # on server shutdown we leave the row as running so the next
                    # boot can mark it interrupted and offer a resume.
                    logger.info("run cancelled episode=%s", episode_id)
                    raise
                except Exception as exc:  # noqa: BLE001 - surface to the UI
                    logger.exception("run failed episode=%s", episode_id)
                    text = str(exc) if isinstance(exc, ProviderError) else (
                        f"{type(exc).__name__}: {exc}"
                    )
                    message = redact(text)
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
                        await self._store_usage(episode_id, runtime)
                    except Exception:  # noqa: BLE001 - never mask the real error
                        logger.debug("could not persist usage for %s", episode_id)
                    if runtime is not self.runtime:
                        self._usage_base.pop(episode_id, None)
                        await runtime.aclose_keyed()

    async def _persist(
        self,
        episode_id: str,
        values: dict[str, Any],
        redact: Callable[[str], str] = lambda text: text,
    ) -> None:
        if not values:
            return
        values = {key: value for key, value in values.items() if not key.startswith("__")}
        await self._persist_logs(episode_id, values.get("logs") or [], redact)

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

    async def _persist_logs(
        self,
        episode_id: str,
        logs: list[dict[str, Any]],
        redact: Callable[[str], str] = lambda text: text,
    ) -> None:
        stored = self._log_counts.get(episode_id)
        if stored is None:
            stored = await self.runtime.store.count_events(episode_id)
        if len(logs) < stored:
            stored = 0
        if len(logs) > stored:
            fresh = [
                {**entry, "message": redact(str(entry.get("message", "")))}
                if isinstance(entry, dict)
                else entry
                for entry in logs[stored:]
            ]
            await self.runtime.store.add_events(episode_id, fresh)
        self._log_counts[episode_id] = max(stored, len(logs))

    async def _announce_completed(
        self, episode_id: str, values: dict[str, Any], keys: UserKeys | None
    ) -> None:
        try:
            assert self.on_completed is not None
            await self.on_completed(episode_id, values, keys)
        except Exception:  # noqa: BLE001 - the episode itself has shipped
            logger.exception("follow-up failed episode=%s", episode_id)

    async def _settle(
        self, episode_id: str, runtime: Runtime | None = None
    ) -> dict[str, Any]:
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
        await self._store_usage(episode_id, runtime)
        return values if not interrupts and not snapshot.next else {}

    async def _store_usage(self, episode_id: str, runtime: Runtime | None = None) -> None:
        usage: dict[str, Any] = dict((runtime or self.runtime).llm.usage_for(episode_id))
        base = self._usage_base.get(episode_id)
        if base and usage.get("calls"):
            usage = _add_usage(base, usage)
        if usage.get("calls"):
            await self.runtime.store.update_episode(episode_id, usage=usage)


def _add_usage(base: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    by_node = dict(base.get("by_node") or {})
    for node, tokens in (run.get("by_node") or {}).items():
        by_node[node] = by_node.get(node, 0) + tokens
    return {
        "calls": int(base.get("calls", 0)) + int(run.get("calls", 0)),
        "prompt_tokens": int(base.get("prompt_tokens", 0)) + int(run.get("prompt_tokens", 0)),
        "completion_tokens": int(base.get("completion_tokens", 0))
        + int(run.get("completion_tokens", 0)),
        "latency_s": round(float(base.get("latency_s", 0)) + float(run.get("latency_s", 0)), 2),
        "by_node": by_node,
    }
