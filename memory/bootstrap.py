"""Create the first admin at startup from ADMIN_EMAIL / ADMIN_PASSWORD.

Runs only while the studio has no admin; an existing account is never
changed, so a password changed later in Settings stays changed.
"""

from __future__ import annotations

from core.config import Settings
from core.logging import get_logger
from core.security import password_problem
from memory.accounts import normalize_email
from memory.store import MemoryStore

logger = get_logger("lullaroo.bootstrap")


async def ensure_admin(store: MemoryStore, settings: Settings) -> str:
    """Create the configured admin if needed; returns what happened (for logs/tests)."""
    if not settings.auth_enabled:
        return "accounts off"
    email = normalize_email(settings.admin_email)
    password = settings.admin_password.get_secret_value()
    has_admin = any(user["role"] == "admin" for user in await store.list_users())
    if has_admin:
        return "admin exists"
    if not email or not password:
        logger.warning(
            "No admin account yet. Set ADMIN_EMAIL and ADMIN_PASSWORD in .env and restart, "
            "or run: python -m api.admin_cli create-admin --email you@example.com"
        )
        return "not configured"
    problem = password_problem(password)
    if problem:
        logger.error("ADMIN_PASSWORD refused (%s) — no admin account was created.", problem)
        return "weak password"
    if await store.find_user_by_email(email):
        logger.error(
            "ADMIN_EMAIL %s already belongs to a member; promote it from the command line "
            "or choose another email.",
            email,
        )
        return "email taken"
    first = await store.count_users() == 0
    user = await store.create_user(
        email=email, password=password, name=settings.admin_name, role="admin"
    )
    claimed = await store.claim_unowned_series(user["id"]) if first else 0
    logger.info(
        "Created the admin account %s from ADMIN_EMAIL%s.",
        email,
        f" ({claimed} existing series now belong to it)" if claimed else "",
    )
    return "created"
