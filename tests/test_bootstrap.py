"""The admin from ADMIN_EMAIL / ADMIN_PASSWORD is created once, then left alone."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.config import Settings
from memory.bootstrap import ensure_admin
from memory.store import DEFAULT_SERIES_ID, MemoryStore

PASSWORD = "starting password 1"


def settings(tmp_path: Path, **values: Any) -> Settings:
    base: dict[str, Any] = {"data_dir": tmp_path, "demo_mode": "on"}
    base.update(values)
    return Settings(_env_file=None, **base)


async def test_admin_is_created_once_and_owns_existing_series(tmp_path: Path) -> None:
    config = settings(tmp_path, admin_email="Me@Example.com", admin_password=PASSWORD)
    store = MemoryStore(config)
    await store.init()
    try:
        assert await ensure_admin(store, config) == "created"
        admin = await store.authenticate("me@example.com", PASSWORD)
        assert admin is not None and admin["role"] == "admin"
        series = await store.get_series(DEFAULT_SERIES_ID)
        assert series is not None and series["owner_id"] == admin["id"]

        # A password changed later in Settings survives the next start.
        await store.set_password(admin["id"], "changed in settings 1")
        assert await ensure_admin(store, config) == "admin exists"
        assert await store.authenticate("me@example.com", "changed in settings 1")
        assert await store.authenticate("me@example.com", PASSWORD) is None
        assert await store.count_users() == 1
    finally:
        await store.close()


async def test_nothing_is_created_without_config_or_with_a_weak_password(tmp_path: Path) -> None:
    store = MemoryStore(settings(tmp_path))
    await store.init()
    try:
        assert await ensure_admin(store, settings(tmp_path)) == "not configured"
        weak = settings(tmp_path, admin_email="me@example.com", admin_password="short")
        assert await ensure_admin(store, weak) == "weak password"
        assert await store.count_users() == 0
    finally:
        await store.close()


def test_the_admin_password_never_shows_in_settings_output(tmp_path: Path) -> None:
    config = settings(tmp_path, admin_email="me@example.com", admin_password=PASSWORD)
    assert PASSWORD not in repr(config) and PASSWORD not in str(config.model_dump())
