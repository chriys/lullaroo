"""French series: every agent writes in French; English stays the default."""

from __future__ import annotations

from typing import Any

from core.language import (
    current_language,
    language_scope,
    normalize_language,
    with_language_directive,
)
from graph.build import build_graph
from memory.models import SeriesBible


def test_directive_only_for_french() -> None:
    assert with_language_directive("SYSTEM") == "SYSTEM"
    with language_scope("fr"):
        prompt = with_language_directive("SYSTEM")
        assert prompt.startswith("SYSTEM") and "French" in prompt and "JSON keys" in prompt
    assert current_language() == "en"
    assert normalize_language("FR-fr") == "fr" and normalize_language("de") == "en"


def test_series_language_defaults_to_english_and_survives_round_trips() -> None:
    assert SeriesBible().language == "en"
    bible = SeriesBible.model_validate({"title": "La Maison", "language": "fr"})
    assert SeriesBible.model_validate(bible.model_dump()).language == "fr"


async def test_graph_nodes_run_in_the_series_language(monkeypatch: Any) -> None:
    from graph import nodes

    seen: list[str] = []

    async def fake_prepare(state: Any, rt: Any) -> dict[str, Any]:
        seen.append(current_language())
        return {}

    monkeypatch.setattr(nodes, "prepare", fake_prepare)

    class FakeRuntime:
        settings = type("S", (), {"max_outline_iterations": 1, "max_script_iterations": 1})()

    graph = build_graph(FakeRuntime())  # type: ignore[arg-type]
    prepare = graph.nodes["prepare"].bound
    await prepare.ainvoke({"series_bible": {"language": "fr"}})
    await prepare.ainvoke({"series_bible": {}})
    assert seen == ["fr", "en"]


async def test_language_scope_works_with_async_with() -> None:
    import contextlib

    @contextlib.asynccontextmanager
    async def runtime():  # type: ignore[no-untyped-def]
        yield "rt"

    async with runtime() as rt, language_scope("fr"):
        assert rt == "rt" and current_language() == "fr"
    assert current_language() == "en"


def test_ideas_route_runs_in_the_requested_language(tmp_path: Any, monkeypatch: Any) -> None:
    from types import SimpleNamespace

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from agents import concept_strategist
    from api import routes
    from core.config import Settings
    from memory.models import SeriesConcept

    ENGINE = routes.public_genres()[0]["id"]  # noqa: N806
    seen: list[str] = []

    real_run = concept_strategist.run

    async def spy_run(ctx: Any, **kwargs: Any) -> list[SeriesConcept]:
        seen.append(current_language())
        return await real_run(ctx, **kwargs)  # demo mode: no provider call

    monkeypatch.setattr(concept_strategist, "run", spy_run)
    settings = Settings(_env_file=None, data_dir=tmp_path, auth_enabled=False, demo_mode="on")
    runtime = SimpleNamespace(settings=settings, llm=None)
    runtime.with_keys = lambda _keys: runtime
    app = FastAPI()
    app.include_router(routes.router)
    app.state.runtime = runtime

    response = TestClient(app).post(
        "/api/series/ideas", json={"engine_ids": [ENGINE], "language": "fr"}
    )
    assert response.status_code == 200, response.text
    assert seen == ["fr"]
    assert response.json()["concepts"][0]["language"] == "fr"
