"""FastAPI sidecar for self-hosted Stable Audio 3 sound effects."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from services.sfx.audio import encode_wav, wav_duration
from services.sfx.backends import SFXBackend, build_backend
from services.sfx.config import SFXServiceSettings, get_settings

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("lullaroo.sfx_service")


class SFXRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=2_000)
    duration_s: float = Field(default=5.0, gt=0.0, le=600.0)
    seed: int = -1
    steps: int = Field(default=8, ge=1, le=100)
    cfg_scale: float = Field(default=1.0, ge=0.0, le=20.0)


def create_app(settings: SFXServiceSettings | None = None) -> FastAPI:
    config = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = config
        app.state.backend = None
        app.state.load_error = ""
        app.state.semaphore = asyncio.Semaphore(max(1, config.sa3_max_concurrency))
        if config.sa3_model_cache:
            os.environ.setdefault("HF_HOME", config.sa3_model_cache)
        logger.info(
            "starting SFX sidecar backend=%s model=%s device=%s",
            config.sa3_backend,
            config.resolved_model,
            config.sa3_device,
        )
        try:
            app.state.backend = await asyncio.to_thread(build_backend, config)
        except Exception as exc:  # noqa: BLE001 - keep the service up for /healthz
            app.state.load_error = f"{type(exc).__name__}: {exc}"
            logger.exception("SFX model failed to load")
        try:
            yield
        finally:
            backend: SFXBackend | None = app.state.backend
            if backend is not None:
                backend.close()

    app = FastAPI(
        title="Lullaroo SFX sidecar",
        version="0.1.0",
        description="Self-hosted Stable Audio 3 sound-effects generation",
        lifespan=lifespan,
    )

    @app.get("/")
    async def index() -> dict[str, str]:
        return {
            "service": "lullaroo-sfx",
            "model": config.resolved_model,
            "backend": config.sa3_backend,
            "docs": "/docs",
        }

    @app.get("/healthz")
    async def healthz() -> JSONResponse:
        backend: SFXBackend | None = app.state.backend
        if backend is None:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "error" if app.state.load_error else "loading",
                    "error": app.state.load_error,
                },
            )
        return JSONResponse(
            status_code=200,
            content={
                "status": "ready",
                "model": backend.model,
                "device": backend.device,
                "backend": backend.name,
                "sample_rate": backend.sample_rate,
            },
        )

    @app.get("/readyz")
    async def readyz() -> JSONResponse:
        return await healthz()

    @app.post("/v1/sfx")
    async def generate(
        body: SFXRequest,
        x_sfx_token: str | None = Header(default=None, alias="X-SFX-Token"),
    ) -> Response:
        if config.sfx_api_token and x_sfx_token != config.sfx_api_token:
            raise HTTPException(status_code=401, detail="Invalid SFX token")
        backend: SFXBackend | None = app.state.backend
        if backend is None:
            detail = app.state.load_error or "SFX model is still loading"
            raise HTTPException(status_code=503, detail=detail)

        duration = min(max(float(body.duration_s), 0.5), config.sa3_max_duration_s)
        steps = min(max(int(body.steps), 1), 100)
        cfg_scale = min(max(float(body.cfg_scale), 0.0), 20.0)
        prompt = body.prompt.strip()
        if not prompt.lower().startswith("tracktype:"):
            prompt = f"TrackType: SFX. {prompt}"
        prompt = prompt[:2_000]

        request_id = uuid4().hex[:12]
        started = time.perf_counter()
        try:
            async with app.state.semaphore:
                samples = await asyncio.to_thread(
                    backend.generate,
                    prompt=prompt,
                    duration_s=duration,
                    seed=int(body.seed),
                    steps=steps,
                    cfg_scale=cfg_scale,
                )
            wav = encode_wav(samples, backend.sample_rate)
        except Exception as exc:  # noqa: BLE001 - report generation failures as 500
            logger.exception("generation failed request=%s", request_id)
            raise HTTPException(
                status_code=500,
                detail=f"generation failed: {type(exc).__name__}: {exc}",
            ) from exc

        elapsed = time.perf_counter() - started
        actual = wav_duration(wav)
        logger.info(
            "sfx request=%s model=%s duration=%.2fs elapsed=%.2fs bytes=%d",
            request_id,
            backend.model,
            actual,
            elapsed,
            len(wav),
        )
        return Response(
            content=wav,
            media_type="audio/wav",
            headers={
                "X-SFX-Model": backend.model,
                "X-SFX-Seed": str(body.seed),
                "X-SFX-Duration-S": f"{actual:.3f}",
                "X-SFX-Request-Id": request_id,
            },
        )

    return app


app = create_app()
