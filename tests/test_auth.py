"""Accounts: invite-only sign-up, sessions, and private work per user."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from api import auth
from api.auth import admin_router, public_router
from api.routes import router
from core.config import Settings
from core.security import hash_password, verify_password
from memory.store import DEFAULT_SERIES_ID, MemoryStore

PASSWORD = "correct horse battery"


@pytest.fixture
async def studio(tmp_path: Path) -> AsyncIterator[tuple[FastAPI, MemoryStore]]:
    settings = Settings(
        _env_file=None, data_dir=tmp_path, demo_mode="on", login_attempts=3
    )
    store = MemoryStore(settings)
    await store.init()
    app = FastAPI()
    app.include_router(public_router)
    app.include_router(admin_router)
    app.include_router(router)
    app.state.runtime = SimpleNamespace(settings=settings, store=store)
    auth.throttle = auth._LoginThrottle()
    yield app, store
    await store.close()


def client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def signed_in(app: FastAPI, email: str, password: str = PASSWORD) -> httpx.AsyncClient:
    browser = client(app)
    response = await browser.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return browser


async def make_series(store: MemoryStore, title: str, owner_id: str) -> str:
    bible = await store.get_series_bible(DEFAULT_SERIES_ID)
    bible.title = title
    characters = await store.get_character_bible(DEFAULT_SERIES_ID)
    record = await store.create_series(bible=bible, characters=characters, owner_id=owner_id)
    return record["id"]


def test_passwords_are_salted_and_verified() -> None:
    first, second = hash_password(PASSWORD), hash_password(PASSWORD)
    assert first != second and PASSWORD not in first
    assert verify_password(PASSWORD, first) and not verify_password("wrong password", first)


async def test_everything_needs_a_session_except_health(studio: Any) -> None:
    app, _ = studio
    async with client(app) as anonymous:
        refused = await anonymous.get("/api/series")
        assert refused.status_code == 401
        assert refused.headers["www-authenticate"] == "Session"
        health = await anonymous.get("/api/health")
        assert health.status_code == 200 and health.json()["episodes"] == 0


async def test_sign_in_sign_out_and_wrong_passwords(studio: Any) -> None:
    app, store = studio
    await store.create_user(email="Admin@Example.com", password=PASSWORD, role="admin")
    async with client(app) as browser:
        wrong = await browser.post(
            "/api/auth/login", json={"email": "admin@example.com", "password": "nope"}
        )
        assert wrong.status_code == 401
        ok = await browser.post(
            "/api/auth/login", json={"email": "ADMIN@example.com", "password": PASSWORD}
        )
        assert ok.status_code == 200 and "password_hash" not in ok.json()["user"]
        cookie = ok.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=lax" in cookie
        assert (await browser.get("/api/auth/me")).json()["user"]["role"] == "admin"
        await browser.post("/api/auth/logout")
        assert (await browser.get("/api/series")).status_code == 401


async def test_repeated_failures_are_throttled(studio: Any) -> None:
    app, store = studio
    await store.create_user(email="a@example.com", password=PASSWORD, role="admin")
    async with client(app) as browser:
        for _ in range(3):
            await browser.post("/api/auth/login", json={"email": "a@example.com", "password": "x"})
        blocked = await browser.post(
            "/api/auth/login", json={"email": "a@example.com", "password": PASSWORD}
        )
        assert blocked.status_code == 429


async def test_invite_creates_one_account_once(studio: Any) -> None:
    app, store = studio
    await store.create_user(email="admin@example.com", password=PASSWORD, role="admin")
    admin = await signed_in(app, "admin@example.com")
    created = await admin.post("/api/admin/invites", json={"email": "Mia@Example.com"})
    assert created.status_code == 201
    token = created.json()["path"].removeprefix("/invite/")

    async with client(app) as guest:
        view = await guest.get(f"/api/auth/invites/{token}")
        assert view.json() == {"kind": "invite", "email": "mia@example.com", "role": "member"}
        short = await guest.post(f"/api/auth/invites/{token}/accept", json={"password": "short"})
        assert short.status_code == 400
        joined = await guest.post(
            f"/api/auth/invites/{token}/accept", json={"password": PASSWORD, "name": "Mia"}
        )
        assert joined.status_code == 200
        assert (await guest.get("/api/auth/me")).json()["user"]["email"] == "mia@example.com"
        again = await guest.post(f"/api/auth/invites/{token}/accept", json={"password": PASSWORD})
        assert again.status_code == 400

    member = await signed_in(app, "mia@example.com")
    assert (await member.get("/api/admin/users")).status_code == 403
    await admin.aclose()
    await member.aclose()


async def test_members_see_only_their_own_work(studio: Any) -> None:
    app, store = studio
    admin_user = await store.create_user(email="admin@example.com", password=PASSWORD, role="admin")
    await store.claim_unowned_series(admin_user["id"])
    mia = await store.create_user(email="mia@example.com", password=PASSWORD)
    await store.create_user(email="leo@example.com", password=PASSWORD)
    mia_series = await make_series(store, "Mia's Lighthouse", mia["id"])
    await store.create_episode(
        episode_id="ep-mia", title="Mia one", brief={}, series_id=mia_series
    )

    admin = await signed_in(app, "admin@example.com")
    as_mia = await signed_in(app, "mia@example.com")
    as_leo = await signed_in(app, "leo@example.com")

    mia_ids = {card["id"] for card in (await as_mia.get("/api/series")).json()["series"]}
    assert mia_ids == {mia_series}
    assert (await as_leo.get("/api/series")).json()["series"] == []
    admin_ids = {card["id"] for card in (await admin.get("/api/series")).json()["series"]}
    assert {mia_series, DEFAULT_SERIES_ID} <= admin_ids

    assert (await as_leo.get(f"/api/series/{mia_series}")).status_code == 404
    assert (await as_mia.get(f"/api/series/{DEFAULT_SERIES_ID}")).status_code == 404
    assert (await as_leo.get("/api/episodes/ep-mia")).status_code == 404
    assert (await as_leo.get("/api/episodes/ep-mia/artifacts/audio")).status_code == 404
    assert [row["id"] for row in (await as_mia.get("/api/episodes")).json()["episodes"]] == [
        "ep-mia"
    ]
    assert (await as_leo.get("/api/episodes")).json()["episodes"] == []
    for browser in (admin, as_mia, as_leo):
        await browser.aclose()


async def test_disabling_signs_out_and_the_last_admin_stays(studio: Any) -> None:
    app, store = studio
    admin_user = await store.create_user(email="admin@example.com", password=PASSWORD, role="admin")
    mia = await store.create_user(email="mia@example.com", password=PASSWORD)
    admin = await signed_in(app, "admin@example.com")
    as_mia = await signed_in(app, "mia@example.com")

    disabled = await admin.patch(f"/api/admin/users/{mia['id']}", json={"disabled": True})
    assert disabled.status_code == 200
    assert (await as_mia.get("/api/series")).status_code == 401
    self_demote = await admin.patch(f"/api/admin/users/{admin_user['id']}", json={"role": "member"})
    assert self_demote.status_code == 400

    reset = await admin.post(f"/api/admin/users/{admin_user['id']}/reset")
    token = reset.json()["path"].removeprefix("/invite/")
    async with client(app) as browser:
        await browser.post(f"/api/auth/invites/{token}/accept", json={"password": "a brand new password"})
    assert (await admin.get("/api/series")).status_code == 401  # other sessions ended
    await signed_in(app, "admin@example.com", "a brand new password")
    await admin.aclose()
    await as_mia.aclose()


async def test_admin_transfers_a_series_to_a_member(studio: Any) -> None:
    app, store = studio
    admin_user = await store.create_user(email="admin@example.com", password=PASSWORD, role="admin")
    await store.claim_unowned_series(admin_user["id"])
    mia = await store.create_user(email="mia@example.com", password=PASSWORD)
    admin = await signed_in(app, "admin@example.com")
    as_mia = await signed_in(app, "mia@example.com")
    assert (await as_mia.get(f"/api/series/{DEFAULT_SERIES_ID}")).status_code == 404

    listed = (await admin.get("/api/admin/series")).json()["series"]
    assert {"id": DEFAULT_SERIES_ID, "owner_id": admin_user["id"]}.items() <= next(
        item for item in listed if item["id"] == DEFAULT_SERIES_ID
    ).items()
    moved = await admin.post(
        f"/api/admin/series/{DEFAULT_SERIES_ID}/owner", json={"user_id": mia["id"]}
    )
    assert moved.status_code == 200
    assert (await as_mia.get(f"/api/series/{DEFAULT_SERIES_ID}")).status_code == 200
    assert (await admin.get(f"/api/series/{DEFAULT_SERIES_ID}")).status_code == 200  # admin sees all

    assert (
        await as_mia.post(f"/api/admin/series/{DEFAULT_SERIES_ID}/owner", json={"user_id": mia["id"]})
    ).status_code == 403
    assert (
        await admin.post("/api/admin/series/nope/owner", json={"user_id": mia["id"]})
    ).status_code == 404
    await admin.aclose()
    await as_mia.aclose()


async def test_keys_saved_to_the_account_survive_signing_out(studio: Any) -> None:
    app, store = studio
    await store.create_user(email="mia@example.com", password=PASSWORD)
    await store.create_user(email="leo@example.com", password=PASSWORD)
    secret = "sk-mia-very-secret-key"
    keys = {
        "llm_preset": "deepseek",
        "llm_base_url": "https://api.deepseek.com",
        "llm_api_key": secret,
        "llm_model": "deepseek-chat",
        "elevenlabs_api_key": "el-mia-voice-key",
    }
    as_mia = await signed_in(app, "mia@example.com")
    assert (await as_mia.get("/api/auth/keys")).json() == {"keys": {}, "saved": False}
    assert (await as_mia.put("/api/auth/keys", json=keys)).status_code == 200
    await as_mia.post("/api/auth/logout")
    await as_mia.aclose()

    # Encrypted at rest: the database never holds the key in clear.
    raw = (store.settings.resolved_data_dir / "lullaroo.db").read_bytes()
    assert secret.encode() not in raw

    again = await signed_in(app, "mia@example.com")
    restored = (await again.get("/api/auth/keys")).json()
    assert restored["saved"] and restored["keys"]["llm_api_key"] == secret
    as_leo = await signed_in(app, "leo@example.com")
    assert (await as_leo.get("/api/auth/keys")).json()["saved"] is False

    assert (await again.delete("/api/auth/keys")).status_code == 200
    assert (await again.get("/api/auth/keys")).json()["saved"] is False
    await again.aclose()
    await as_leo.aclose()
