"""HTTP client and on-disk cache for the self-hosted Stable Audio 3 sidecar."""

from __future__ import annotations

import asyncio
import hashlib
import io
import os
import re
import shutil
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from core.config import Settings
from core.logging import get_logger
from memory.models import SFXAsset, SFXCue

logger = get_logger("lullaroo.sfx")

RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


class SFXError(RuntimeError):
    """The sidecar returned an error or an invalid asset."""


class SFXOffline(SFXError):
    """The sidecar could not be reached after retries."""


@dataclass
class SFXResult:
    asset: SFXAsset
    path: Path
    from_cache: bool = False


@dataclass
class SFXBatch:
    assets: list[SFXAsset] = field(default_factory=list)
    skipped: list[dict[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def wav_info(data: bytes) -> tuple[int, int, float]:
    try:
        with wave.open(io.BytesIO(data), "rb") as handle:
            rate = handle.getframerate()
            channels = handle.getnchannels()
            frames = handle.getnframes()
    except (wave.Error, EOFError) as exc:
        raise SFXError(f"invalid WAV response: {exc}") from exc
    if rate < 8_000 or channels not in (1, 2) or frames <= 0:
        raise SFXError(f"invalid WAV response: {rate} Hz, {channels} ch, {frames} frames")
    return rate, channels, frames / rate


class SFXTool:
    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self._transport = transport
        self._client: httpx.AsyncClient | None = None
        self._health_checked_at = 0.0
        self._health_ok = False
        self._cache_dir = settings.sfx_cache_dir
        self._cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def available(self) -> bool:
        return self.settings.sfx_available

    async def _http(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.settings.sfx_timeout_seconds, connect=20.0),
                transport=self._transport,
            )
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def health(self, *, force: bool = False) -> bool:
        if not self.settings.sfx_available:
            return False
        now = time.monotonic()
        if not force and now - self._health_checked_at < self.settings.sfx_health_ttl_seconds:
            return self._health_ok
        self._health_checked_at = now
        url = self.settings.sfx_sidecar_url.rstrip("/") + "/healthz"
        try:
            response = await (await self._http()).get(url)
            self._health_ok = response.status_code == 200
        except httpx.HTTPError as exc:
            logger.warning("sfx sidecar health failed: %s", exc)
            self._health_ok = False
        return self._health_ok

    # ------------------------------------------------------------------ cache
    def cache_key(self, cue: SFXCue) -> str:
        material = "|".join(
            [
                self.settings.sfx_model,
                cue.prompt,
                f"{cue.duration_s:.3f}",
                str(cue.seed),
                str(self.settings.sfx_steps),
                f"{self.settings.sfx_cfg_scale:.3f}",
            ]
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    def _cache_path(self, key: str) -> Path:
        return self._cache_dir / f"{key}.wav"

    def _asset_path(self, cue: SFXCue, episode_dir: Path) -> Path:
        if not SAFE_ID.match(cue.id):
            raise SFXError(f"unsafe cue id: {cue.id!r}")
        return episode_dir / "audio" / "sfx" / f"{cue.id}.wav"

    def _write_cache(self, key: str, data: bytes) -> Path:
        path = self._cache_path(key)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
        return path

    def _install(self, source: Path, cue: SFXCue, episode_dir: Path) -> Path:
        target = self._asset_path(cue, episode_dir)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            if target.exists():
                target.unlink()
            os.link(source, target)
        except OSError:
            shutil.copy2(source, target)
        return target

    def _asset_from_bytes(
        self,
        cue: SFXCue,
        data: bytes,
        *,
        source: str,
        relative: str,
    ) -> SFXAsset:
        rate, channels, duration = wav_info(data)
        if duration < 0.2:
            raise SFXError(f"WAV too short for cue {cue.id}: {duration:.2f}s")
        return SFXAsset(
            cue_id=cue.id,
            kind=cue.kind,
            path=relative,
            prompt=cue.prompt,
            duration_s=round(duration, 3),
            seed=cue.seed,
            model=self.settings.sfx_model,
            sha256=hashlib.sha256(data).hexdigest(),
            bytes=len(data),
            source=source,  # type: ignore[arg-type]
        )

    # --------------------------------------------------------------- generate
    async def generate(self, cue: SFXCue, episode_dir: Path) -> SFXResult:
        key = self.cache_key(cue)
        cache_path = self._cache_path(key)
        if cache_path.is_file():
            data = cache_path.read_bytes()
            try:
                target = self._install(cache_path, cue, episode_dir)
                relative = str(target.relative_to(episode_dir)).replace(os.sep, "/")
                return SFXResult(
                    asset=self._asset_from_bytes(
                        cue, data, source="cache", relative=relative
                    ),
                    path=target,
                    from_cache=True,
                )
            except (OSError, SFXError) as exc:
                logger.warning("sfx cache unusable for %s: %s", cue.id, exc)
                cache_path.unlink(missing_ok=True)

        payload = {
            "prompt": cue.prompt,
            "duration_s": round(float(cue.duration_s), 3),
            "seed": int(cue.seed),
            "steps": int(self.settings.sfx_steps),
            "cfg_scale": float(self.settings.sfx_cfg_scale),
        }
        data = await self._request(payload)
        relative = f"audio/sfx/{cue.id}.wav"
        asset = self._asset_from_bytes(
            cue, data, source="generated", relative=relative
        )
        cache_path = self._write_cache(key, data)
        target = self._install(cache_path, cue, episode_dir)
        return SFXResult(asset=asset, path=target, from_cache=False)

    async def _request(self, payload: dict[str, Any]) -> bytes:
        url = self.settings.sfx_sidecar_url.rstrip("/") + "/v1/sfx"
        headers = {"Accept": "audio/wav"}
        if self.settings.sfx_api_token:
            headers["X-SFX-Token"] = self.settings.sfx_api_token
        client = await self._http()
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = await client.post(url, json=payload, headers=headers)
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt < 2:
                    await asyncio.sleep(1.2 * (attempt + 1))
                    continue
                raise SFXOffline(f"SFX sidecar unreachable: {exc}") from exc

            if response.status_code < 400:
                content_type = response.headers.get("content-type", "")
                if "audio" not in content_type and not response.content.startswith(b"RIFF"):
                    raise SFXError(
                        f"SFX sidecar returned {content_type or 'unknown content'}"
                    )
                return response.content

            if response.status_code in RETRY_STATUS and attempt < 2:
                retry_after = response.headers.get("Retry-After", "")
                try:
                    delay = min(float(retry_after), 10.0) if retry_after else None
                except ValueError:
                    delay = None
                await asyncio.sleep(
                    delay if delay is not None else 1.2 * (attempt + 1)
                )
                continue

            detail = response.text[:300].replace("\n", " ")
            raise SFXError(f"SFX sidecar {response.status_code}: {detail}")

        raise SFXOffline(f"SFX sidecar unreachable: {last_error}")

    async def generate_many(
        self, cues: list[SFXCue], episode_dir: Path
    ) -> SFXBatch:
        batch = SFXBatch()
        for cue in cues:
            try:
                result = await self.generate(cue, episode_dir)
            except Exception as exc:  # noqa: BLE001 - one bad cue must not kill the run
                logger.warning("sfx cue %s skipped: %s", cue.id, exc)
                batch.skipped.append(
                    {"id": cue.id, "prompt": cue.prompt, "reason": str(exc)[:300]}
                )
                continue
            batch.assets.append(result.asset)
        if batch.skipped:
            batch.notes.append(
                f"{len(batch.skipped)} SFX cue(s) were skipped after sidecar errors."
            )
        await asyncio.to_thread(self.prune_cache)
        return batch

    # ----------------------------------------------------------------- prune
    def prune_cache(self) -> int:
        limit = max(0, int(self.settings.sfx_cache_max_bytes))
        files = sorted(
            (path for path in self._cache_dir.glob("*.wav") if path.is_file()),
            key=lambda path: path.stat().st_mtime,
        )
        total = sum(path.stat().st_size for path in files)
        removed = 0
        for path in files:
            if total <= limit:
                break
            try:
                size = path.stat().st_size
                path.unlink()
                total -= size
                removed += 1
            except OSError:
                continue
        if removed:
            logger.info("pruned %d SFX cache file(s)", removed)
        return removed
