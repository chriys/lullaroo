"""Lullaroo API entry point.

Run locally with:

    uv run uvicorn api.main:app --reload --port 8000

The graph checkpointer (``AsyncSqliteSaver``) is opened for the lifetime of the
process, so runs survive browser refreshes, API restarts and partial failures.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from api.auth import admin_router, public_router
from api.routes import router
from core.config import get_settings
from core.llm import LLMGateway
from core.logging import configure_logging, get_logger
from core.provider_errors import ProviderError
from graph.build import build_graph
from graph.runner import RunManager
from graph.runtime import Runtime
from graph.versions import VersionManager
from memory.bootstrap import ensure_admin
from memory.store import MemoryStore
from tools.artifacts import ArtifactStore
from tools.images import ImageTool
from tools.sfx import SFXTool
from tools.tts import TTSTool
from tools.video import VideoTool

logger = get_logger("lullaroo.api")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()
    settings.ensure_dirs()

    store = MemoryStore(settings)
    await store.init()
    await ensure_admin(store, settings)
    llm = LLMGateway(settings)
    runtime = Runtime(
        settings=settings,
        llm=llm,
        store=store,
        artifacts=ArtifactStore(settings.episodes_dir),
        tts=TTSTool(settings),
        sfx=SFXTool(settings),
        images=ImageTool(settings),
        video=VideoTool(settings),
    )

    saver_cm = AsyncSqliteSaver.from_conn_string(str(settings.checkpoint_path))
    saver = await saver_cm.__aenter__()
    graph = build_graph(runtime, checkpointer=saver)
    versions = VersionManager(graph, runtime)
    manager = RunManager(
        graph,
        runtime,
        graph_factory=lambda keyed: build_graph(keyed, checkpointer=saver),
        on_completed=versions.start_requested,
    )
    await store.mark_stale_versions_failed()

    interrupted = await store.mark_stale_runs_interrupted()
    if interrupted:
        logger.warning("marked %d stale run(s) interrupted", interrupted)

    app.state.settings = settings
    app.state.runtime = runtime
    app.state.graph = graph
    app.state.manager = manager
    app.state.versions = versions

    logger.info(
        "Lullaroo ready · key_mode=%s provider=%s model=%s demo=%s tts=%s images=%s",
        settings.resolved_key_mode,
        settings.active_llm_provider,
        settings.llm_name,
        settings.is_demo,
        settings.tts_available,
        settings.images_available,
    )
    try:
        yield
    finally:
        logger.info("Shutting down Lullaroo")
        await manager.shutdown()
        await versions.shutdown()
        await runtime.aclose()
        try:
            await saver_cm.__aexit__(None, None, None)
        finally:
            await store.close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Lullaroo Studio API",
        version=settings.app_version,
        description="Multi-agent audio drama production line",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition", "X-Spoken-Text", "WWW-Authenticate"],
    )
    app.include_router(public_router)
    app.include_router(admin_router)
    app.include_router(router)

    @app.exception_handler(ProviderError)
    async def provider_refused(request: Request, exc: ProviderError) -> JSONResponse:
        # No credit, quota or a bad key: tell the director what to fix.
        status = {"credit": 402, "limit": 429, "key": 401, "busy": 503}[exc.kind]
        message = str(exc.restated("try again"))
        return JSONResponse(status_code=status, content={"detail": message})

    @app.get("/")
    async def index() -> dict[str, str]:
        return {
            "app": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "api": "/api/health",
            "studio": "http://localhost:3000",
        }

    return app


app = create_app()
