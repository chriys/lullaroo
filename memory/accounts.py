"""Accounts: users, login sessions and invites (mixed into ``MemoryStore``).

The studio is invite-only.  An admin creates the first account from the
command line (``python -m api.admin_cli``) and invites everyone else; a
password reset is an invite bound to an existing account.
"""

from __future__ import annotations

import asyncio
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import aiosqlite

from core.logging import get_logger
from core.secretbox import SecretBox
from core.security import DUMMY_HASH, hash_password, new_token, token_hash, verify_password
from core.utils import now_iso

logger = get_logger("lullaroo.accounts")

Role = Literal["admin", "member"]
ROLES: tuple[str, ...] = ("admin", "member")

ACCOUNTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'member',
    disabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_login_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);
CREATE TABLE IF NOT EXISTS invites (
    id TEXT PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'member',
    user_id TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT
);
CREATE TABLE IF NOT EXISTS user_keys (
    user_id TEXT PRIMARY KEY,
    sealed TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


class AccountError(ValueError):
    """A refused account action, with a message the director can read."""


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def _later(**delta: float) -> str:
    return (datetime.now(UTC) + timedelta(**delta)).isoformat(timespec="seconds")


def _expired(stamp: str | None) -> bool:
    if not stamp:
        return True
    try:
        return datetime.fromisoformat(stamp) <= datetime.now(UTC)
    except ValueError:
        return True


def public_user(row: dict[str, Any]) -> dict[str, Any]:
    """A user as the API shows it (never the password hash)."""
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row.get("name") or "",
        "role": row.get("role") or "member",
        "disabled": bool(row.get("disabled")),
        "created_at": row.get("created_at"),
        "last_login_at": row.get("last_login_at"),
    }


class AccountsMixin:
    """Requires ``self.conn`` (aiosqlite) and ``self._lock`` from ``MemoryStore``."""

    conn: aiosqlite.Connection
    _lock: asyncio.Lock
    settings: Any
    _secretbox: SecretBox | None = None

    async def _init_accounts(self) -> None:
        await self.conn.executescript(ACCOUNTS_SCHEMA)
        rows = await (await self.conn.execute("PRAGMA table_info(series)")).fetchall()
        if "owner_id" not in {row["name"] for row in rows}:
            await self.conn.execute("ALTER TABLE series ADD COLUMN owner_id TEXT")
            logger.info("migrated series: added owner_id")
        await self.conn.commit()

    # ------------------------------------------------------------------ users
    async def count_users(self) -> int:
        row = await (await self.conn.execute("SELECT COUNT(*) AS n FROM users")).fetchone()
        return int(row["n"]) if row else 0

    async def get_user(self, user_id: str) -> dict[str, Any] | None:
        row = await (
            await self.conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        ).fetchone()
        return dict(row) if row else None

    async def find_user_by_email(self, email: str) -> dict[str, Any] | None:
        row = await (
            await self.conn.execute(
                "SELECT * FROM users WHERE email = ?", (normalize_email(email),)
            )
        ).fetchone()
        return dict(row) if row else None

    async def list_users(self) -> list[dict[str, Any]]:
        rows = await (
            await self.conn.execute("SELECT * FROM users ORDER BY created_at ASC")
        ).fetchall()
        return [dict(row) for row in rows]

    async def create_user(
        self, *, email: str, password: str, name: str = "", role: Role = "member"
    ) -> dict[str, Any]:
        email = normalize_email(email)
        if role not in ROLES:
            raise AccountError(f"Unknown role: {role}")
        if await self.find_user_by_email(email):
            raise AccountError("An account with this email already exists.")
        user_id = f"u-{secrets.token_hex(6)}"
        async with self._lock:
            await self.conn.execute(
                "INSERT INTO users (id, email, name, password_hash, role, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, email, name.strip(), hash_password(password), role, now_iso()),
            )
            await self.conn.commit()
        logger.info("created %s account %s", role, user_id)
        user = await self.get_user(user_id)
        assert user is not None
        return user

    async def update_user(
        self,
        user_id: str,
        *,
        role: Role | None = None,
        disabled: bool | None = None,
        name: str | None = None,
    ) -> dict[str, Any] | None:
        user = await self.get_user(user_id)
        if user is None:
            return None
        if role is not None and role not in ROLES:
            raise AccountError(f"Unknown role: {role}")
        losing_admin = user["role"] == "admin" and (
            (role is not None and role != "admin") or disabled is True
        )
        if losing_admin and await self._active_admins() <= 1:
            raise AccountError("The studio needs at least one active admin.")
        updates: dict[str, Any] = {}
        if role is not None:
            updates["role"] = role
        if disabled is not None:
            updates["disabled"] = 1 if disabled else 0
        if name is not None:
            updates["name"] = name.strip()
        if updates:
            sets = ", ".join(f"{key} = ?" for key in updates)
            async with self._lock:
                await self.conn.execute(
                    f"UPDATE users SET {sets} WHERE id = ?", (*updates.values(), user_id)
                )
                if disabled:
                    await self.conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
                await self.conn.commit()
        return await self.get_user(user_id)

    async def _active_admins(self) -> int:
        row = await (
            await self.conn.execute(
                "SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND disabled = 0"
            )
        ).fetchone()
        return int(row["n"]) if row else 0

    async def set_password(self, user_id: str, password: str, *, keep_session: str = "") -> None:
        """Change a password and sign the account out everywhere else."""
        async with self._lock:
            await self.conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (hash_password(password), user_id),
            )
            await self.conn.execute(
                "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                (user_id, token_hash(keep_session) if keep_session else ""),
            )
            await self.conn.commit()

    async def check_password(self, user_id: str, password: str) -> bool:
        user = await self.get_user(user_id)
        return bool(user) and verify_password(password, user["password_hash"])

    async def authenticate(self, email: str, password: str) -> dict[str, Any] | None:
        user = await self.find_user_by_email(email)
        # Hash even for unknown emails so timing does not reveal who has an account.
        valid = verify_password(password, user["password_hash"] if user else DUMMY_HASH)
        if not user or not valid or user.get("disabled"):
            return None
        return user

    # --------------------------------------------------------------- sessions
    async def create_session(self, user_id: str, *, days: float) -> str:
        token = new_token()
        stamp = now_iso()
        async with self._lock:
            await self.conn.execute(
                "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) "
                "VALUES (?, ?, ?, ?)",
                (token_hash(token), user_id, stamp, _later(days=days)),
            )
            await self.conn.execute(
                "UPDATE users SET last_login_at = ? WHERE id = ?", (stamp, user_id)
            )
            await self.conn.execute(
                "DELETE FROM sessions WHERE expires_at <= ?", (stamp,)
            )
            await self.conn.commit()
        return token

    async def user_for_session(self, token: str) -> dict[str, Any] | None:
        if not token:
            return None
        row = await (
            await self.conn.execute(
                "SELECT u.*, s.expires_at AS session_expires FROM sessions s "
                "JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?",
                (token_hash(token),),
            )
        ).fetchone()
        if row is None:
            return None
        user = dict(row)
        if user.get("disabled") or _expired(user.pop("session_expires", None)):
            return None
        return user

    async def delete_session(self, token: str) -> None:
        async with self._lock:
            await self.conn.execute(
                "DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),)
            )
            await self.conn.commit()

    # ---------------------------------------------------------------- invites
    async def create_invite(
        self,
        *,
        created_by: str,
        days: float,
        email: str = "",
        role: Role = "member",
        user_id: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        """A single-use link: a new account, or (with ``user_id``) a password reset."""
        if role not in ROLES:
            raise AccountError(f"Unknown role: {role}")
        email = normalize_email(email)
        if user_id is None and email and await self.find_user_by_email(email):
            raise AccountError("An account with this email already exists.")
        token = new_token()
        invite_id = f"inv-{secrets.token_hex(5)}"
        async with self._lock:
            await self.conn.execute(
                "INSERT INTO invites (id, token_hash, email, role, user_id, created_by, "
                "created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    invite_id,
                    token_hash(token),
                    email,
                    role,
                    user_id,
                    created_by,
                    now_iso(),
                    _later(days=days),
                ),
            )
            await self.conn.commit()
        invite = await self._invite_by_id(invite_id)
        assert invite is not None
        return invite, token

    async def _invite_by_id(self, invite_id: str) -> dict[str, Any] | None:
        row = await (
            await self.conn.execute("SELECT * FROM invites WHERE id = ?", (invite_id,))
        ).fetchone()
        return self._public_invite(dict(row)) if row else None

    @staticmethod
    def _public_invite(row: dict[str, Any]) -> dict[str, Any]:
        row.pop("token_hash", None)
        row["kind"] = "reset" if row.get("user_id") else "invite"
        row["expired"] = _expired(row.get("expires_at"))
        return row

    async def list_invites(self) -> list[dict[str, Any]]:
        rows = await (
            await self.conn.execute(
                "SELECT * FROM invites WHERE used_at IS NULL ORDER BY created_at DESC"
            )
        ).fetchall()
        return [self._public_invite(dict(row)) for row in rows]

    async def open_invite(self, token: str) -> dict[str, Any] | None:
        """The unused, unexpired invite for ``token``, or None."""
        row = await (
            await self.conn.execute(
                "SELECT * FROM invites WHERE token_hash = ?", (token_hash(token),)
            )
        ).fetchone()
        if row is None:
            return None
        invite = self._public_invite(dict(row))
        if invite.get("used_at") or invite["expired"]:
            return None
        return invite

    async def accept_invite(
        self, token: str, *, password: str, email: str = "", name: str = ""
    ) -> dict[str, Any]:
        invite = await self.open_invite(token)
        if invite is None:
            raise AccountError("This link has expired or was already used.")
        # Claim the invite first so the same link cannot be used twice at once.
        async with self._lock:
            cursor = await self.conn.execute(
                "UPDATE invites SET used_at = ? WHERE id = ? AND used_at IS NULL",
                (now_iso(), invite["id"]),
            )
            await self.conn.commit()
        if not cursor.rowcount:
            raise AccountError("This link has expired or was already used.")
        try:
            if invite["user_id"]:
                user = await self.get_user(invite["user_id"])
                if user is None or user.get("disabled"):
                    raise AccountError("This account is no longer active.")
                await self.set_password(user["id"], password)
                return user
            email = invite["email"] or normalize_email(email)
            if not email:
                raise AccountError("Enter your email address.")
            return await self.create_user(
                email=email, password=password, name=name, role=invite["role"]
            )
        except AccountError:
            async with self._lock:  # give the link back so they can fix and retry
                await self.conn.execute(
                    "UPDATE invites SET used_at = NULL WHERE id = ?", (invite["id"],)
                )
                await self.conn.commit()
            raise

    async def revoke_invite(self, invite_id: str) -> bool:
        async with self._lock:
            cursor = await self.conn.execute(
                "DELETE FROM invites WHERE id = ? AND used_at IS NULL", (invite_id,)
            )
            await self.conn.commit()
        return (cursor.rowcount or 0) > 0

    # -------------------------------------------------------------- ownership
    async def claim_unowned_series(self, user_id: str) -> int:
        """Give series created before accounts existed to ``user_id``."""
        async with self._lock:
            cursor = await self.conn.execute(
                "UPDATE series SET owner_id = ? WHERE owner_id IS NULL", (user_id,)
            )
            await self.conn.commit()
        return cursor.rowcount or 0

    async def set_series_owner(self, series_id: str, user_id: str) -> bool:
        """Hand a series (and so its episodes) to another account."""
        async with self._lock:
            cursor = await self.conn.execute(
                "UPDATE series SET owner_id = ? WHERE id = ?", (user_id, series_id)
            )
            await self.conn.commit()
        return bool(cursor.rowcount)

    # ---------------------------------------------------------- saved keys
    def _box(self) -> SecretBox:
        if self._secretbox is None:
            self._secretbox = SecretBox.from_settings(self.settings)
        return self._secretbox

    async def get_user_keys(self, user_id: str) -> dict[str, Any] | None:
        """The provider keys saved to an account (decrypted), or None."""
        row = await (
            await self.conn.execute("SELECT sealed FROM user_keys WHERE user_id = ?", (user_id,))
        ).fetchone()
        if not row:
            return None
        data = self._box().open(row["sealed"])
        if data is None:
            logger.warning("Saved keys for one account could not be decrypted (secret changed?).")
        return data

    async def save_user_keys(self, user_id: str, data: dict[str, Any]) -> None:
        sealed = self._box().seal(data)
        async with self._lock:
            await self.conn.execute(
                "INSERT INTO user_keys (user_id, sealed, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET sealed = excluded.sealed, "
                "updated_at = excluded.updated_at",
                (user_id, sealed, now_iso()),
            )
            await self.conn.commit()

    async def delete_user_keys(self, user_id: str) -> None:
        async with self._lock:
            await self.conn.execute("DELETE FROM user_keys WHERE user_id = ?", (user_id,))
            await self.conn.commit()
