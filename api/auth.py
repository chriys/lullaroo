"""Sign-in, sessions, invites and account administration.

Sessions are an opaque token in an HttpOnly cookie.  Every ``/api`` route
needs a signed-in user except the health check and the routes in
``public_router`` (sign in, open an invite).  Admins see and manage
everything; members see only their own series and episodes.
"""

from __future__ import annotations

import re
import time
from collections import defaultdict, deque
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from core.security import password_problem
from memory.accounts import AccountError, public_user

SESSION_COOKIE = "lullaroo_session"
PUBLIC_PATHS = {"/api/health"}
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# A signed-in stand-in when AUTH_ENABLED=false (local experiments, tests).
LOCAL_ADMIN: dict[str, Any] = {
    "id": "local",
    "email": "local@lullaroo",
    "name": "Local admin",
    "role": "admin",
    "disabled": 0,
    "created_at": None,
    "last_login_at": None,
}


class AuthRequired(HTTPException):
    def __init__(self, detail: str = "Sign in to continue.") -> None:
        super().__init__(
            status_code=401, detail=detail, headers={"WWW-Authenticate": "Session"}
        )


# ---------------------------------------------------------------- schemas
class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class AcceptInvite(BaseModel):
    password: str = Field(min_length=1, max_length=256)
    email: str = Field(default="", max_length=254)
    name: str = Field(default="", max_length=80)


class CreateInvite(BaseModel):
    email: str = Field(default="", max_length=254)
    role: Literal["admin", "member"] = "member"


class SavedKeys(BaseModel):
    llm_preset: str = Field(default="", max_length=40)
    llm_base_url: str = Field(default="", max_length=512)
    llm_api_key: str = Field(default="", max_length=512)
    llm_model: str = Field(default="", max_length=512)
    llm_reasoning_effort: str = Field(default="", max_length=20)
    elevenlabs_api_key: str = Field(default="", max_length=512)
    google_tts_api_key: str = Field(default="", max_length=512)
    fal_key: str = Field(default="", max_length=512)


class TransferSeries(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)


class UpdateUser(BaseModel):
    role: Literal["admin", "member"] | None = None
    disabled: bool | None = None
    name: str | None = Field(default=None, max_length=80)


# ---------------------------------------------------------------- helpers
def _store(request: Request) -> Any:
    return request.app.state.runtime.store


def _settings(request: Request) -> Any:
    return request.app.state.runtime.settings


def _client_address(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _is_https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    return proto.split(",")[0].strip() == "https"


def _set_session_cookie(request: Request, response: Response, token: str) -> None:
    days = float(_settings(request).session_days)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(days * 86400),
        httponly=True,
        samesite="lax",
        secure=_is_https(request),
        path="/",
    )


def _check_password(password: str) -> None:
    problem = password_problem(password)
    if problem:
        raise HTTPException(status_code=400, detail=problem)


class _LoginThrottle:
    """Failed sign-ins per client address within a sliding window."""

    def __init__(self) -> None:
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _recent(self, key: str, window: float) -> deque[float]:
        attempts = self._failures[key]
        cutoff = time.monotonic() - window
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        return attempts

    def blocked(self, key: str, limit: int, window: float) -> bool:
        return len(self._recent(key, window)) >= limit

    def fail(self, key: str) -> None:
        self._failures[key].append(time.monotonic())

    def clear(self, key: str) -> None:
        self._failures.pop(key, None)


throttle = _LoginThrottle()


# ------------------------------------------------------------ dependencies
async def optional_user(request: Request) -> dict[str, Any] | None:
    if hasattr(request.state, "user"):
        return request.state.user
    if not _settings(request).auth_enabled:
        user: dict[str, Any] | None = LOCAL_ADMIN
    else:
        token = request.cookies.get(SESSION_COOKIE, "")
        user = await _store(request).user_for_session(token) if token else None
    request.state.user = user
    return user


async def require_user(request: Request) -> dict[str, Any] | None:
    """Router-wide guard: every /api route needs a session, except public ones."""
    if request.url.path in PUBLIC_PATHS or request.method == "OPTIONS":
        return await optional_user(request)
    user = await optional_user(request)
    if user is None:
        raise AuthRequired()
    return user


async def require_admin(request: Request) -> dict[str, Any]:
    user = await require_user(request)
    if not user or user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only an admin can do this.")
    return user


def current_user(request: Request) -> dict[str, Any]:
    """The signed-in user of a request already through ``require_user``."""
    user = getattr(request.state, "user", None)
    if user is None:
        raise AuthRequired()
    return user


def is_admin(user: dict[str, Any] | None) -> bool:
    return bool(user) and user.get("role") == "admin"


def owner_filter(request: Request) -> str | None:
    """None for admins (everything), else the user id to filter by."""
    user = current_user(request)
    return None if is_admin(user) else user["id"]


def can_access(user: dict[str, Any] | None, record: dict[str, Any]) -> bool:
    return is_admin(user) or (bool(user) and record.get("owner_id") == user.get("id"))


# ------------------------------------------------------------------ public
public_router = APIRouter(prefix="/api/auth")


@public_router.post("/login")
async def login(request: Request, response: Response, body: LoginRequest) -> dict[str, Any]:
    settings = _settings(request)
    if not settings.auth_enabled:
        return {"user": public_user(LOCAL_ADMIN)}
    address = _client_address(request)
    window = float(settings.login_window_minutes) * 60
    if throttle.blocked(address, int(settings.login_attempts), window):
        raise HTTPException(
            status_code=429,
            detail="Too many failed sign-ins. Wait a few minutes and try again.",
        )
    user = await _store(request).authenticate(body.email, body.password)
    if user is None:
        throttle.fail(address)
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    throttle.clear(address)
    token = await _store(request).create_session(user["id"], days=settings.session_days)
    _set_session_cookie(request, response, token)
    return {"user": public_user(user)}


@public_router.post("/logout")
async def logout(request: Request, response: Response) -> dict[str, bool]:
    token = request.cookies.get(SESSION_COOKIE, "")
    if token and _settings(request).auth_enabled:
        await _store(request).delete_session(token)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@public_router.get("/me")
async def me(request: Request) -> dict[str, Any]:
    user = await optional_user(request)
    if user is None:
        raise AuthRequired()
    return {"user": public_user(user), "auth_enabled": _settings(request).auth_enabled}


@public_router.get("/invites/{token}")
async def view_invite(request: Request, token: str) -> dict[str, Any]:
    invite = await _store(request).open_invite(token)
    if invite is None:
        raise HTTPException(status_code=404, detail="This link has expired or was already used.")
    email = invite["email"]
    if invite["user_id"]:
        user = await _store(request).get_user(invite["user_id"])
        email = user["email"] if user else ""
    return {"kind": invite["kind"], "email": email, "role": invite["role"]}


@public_router.post("/invites/{token}/accept")
async def accept_invite(
    request: Request, response: Response, token: str, body: AcceptInvite
) -> dict[str, Any]:
    _check_password(body.password)
    if body.email and not EMAIL_PATTERN.match(body.email.strip()):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    store = _store(request)
    try:
        user = await store.accept_invite(
            token, password=body.password, email=body.email, name=body.name
        )
    except AccountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    session = await store.create_session(user["id"], days=_settings(request).session_days)
    _set_session_cookie(request, response, session)
    return {"user": public_user(user)}


@public_router.post("/password")
async def change_password(request: Request, body: PasswordChange) -> dict[str, bool]:
    user = await require_user(request)
    if user is None or user["id"] == LOCAL_ADMIN["id"]:
        raise HTTPException(status_code=400, detail="Accounts are turned off on this server.")
    store = _store(request)
    if not await store.check_password(user["id"], body.current_password):
        raise HTTPException(status_code=400, detail="The current password is wrong.")
    _check_password(body.new_password)
    await store.set_password(
        user["id"], body.new_password, keep_session=request.cookies.get(SESSION_COOKIE, "")
    )
    return {"ok": True}


# -------------------------------------------------------------- saved keys
@public_router.get("/keys")
async def get_saved_keys(request: Request) -> dict[str, Any]:
    """The signed-in user's own provider keys, so every browser they use has them."""
    user = await require_user(request)
    assert user is not None
    saved = await _store(request).get_user_keys(user["id"])
    return {"keys": saved or {}, "saved": saved is not None}


@public_router.put("/keys")
async def put_saved_keys(request: Request, body: SavedKeys) -> dict[str, Any]:
    user = await require_user(request)
    assert user is not None
    data = {name: value.strip() for name, value in body.model_dump().items()}
    store = _store(request)
    if any(value for name, value in data.items() if name != "llm_preset"):
        await store.save_user_keys(user["id"], data)
    else:
        await store.delete_user_keys(user["id"])
    return {"ok": True}


@public_router.delete("/keys")
async def delete_saved_keys(request: Request) -> dict[str, bool]:
    user = await require_user(request)
    assert user is not None
    await _store(request).delete_user_keys(user["id"])
    return {"ok": True}


# ------------------------------------------------------------------- admin
admin_router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])


@admin_router.get("/users")
async def list_users(request: Request) -> dict[str, Any]:
    store = _store(request)
    users = []
    for user in await store.list_users():
        series = await store.list_series(owner_id=user["id"])
        users.append({**public_user(user), "series_count": len(series)})
    return {"users": users}


@admin_router.patch("/users/{user_id}")
async def update_user(request: Request, user_id: str, body: UpdateUser) -> dict[str, Any]:
    if user_id == current_user(request)["id"] and (body.disabled or body.role == "member"):
        raise HTTPException(status_code=400, detail="You cannot demote or disable yourself.")
    try:
        user = await _store(request).update_user(
            user_id, role=body.role, disabled=body.disabled, name=body.name
        )
    except AccountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return {"user": public_user(user)}


@admin_router.get("/invites")
async def list_invites(request: Request) -> dict[str, Any]:
    return {"invites": await _store(request).list_invites()}


@admin_router.post("/invites", status_code=201)
async def create_invite(request: Request, body: CreateInvite) -> dict[str, Any]:
    email = body.email.strip()
    if email and not EMAIL_PATTERN.match(email):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    try:
        invite, token = await _store(request).create_invite(
            created_by=current_user(request)["id"],
            days=_settings(request).invite_days,
            email=email,
            role=body.role,
        )
    except AccountError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"invite": invite, "path": f"/invite/{token}"}


@admin_router.post("/users/{user_id}/reset", status_code=201)
async def create_reset_link(request: Request, user_id: str) -> dict[str, Any]:
    store = _store(request)
    user = await store.get_user(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    invite, token = await store.create_invite(
        created_by=current_user(request)["id"],
        days=_settings(request).invite_days,
        role=user["role"],
        user_id=user_id,
    )
    return {"invite": invite, "path": f"/invite/{token}"}


@admin_router.delete("/invites/{invite_id}")
async def revoke_invite(request: Request, invite_id: str) -> dict[str, bool]:
    if not await _store(request).revoke_invite(invite_id):
        raise HTTPException(status_code=404, detail="Invite not found or already used")
    return {"ok": True}


@admin_router.get("/series")
async def list_all_series(request: Request) -> dict[str, Any]:
    """Every series with its owner, for handing work to another member."""
    series = []
    for record in await _store(request).list_series():
        bible = record.get("bible") or {}
        series.append(
            {
                "id": record["id"],
                "slug": record.get("slug"),
                "title": bible.get("title") or record["id"],
                "status": record.get("status"),
                "owner_id": record.get("owner_id"),
            }
        )
    return {"series": series}


@admin_router.post("/series/{series_id}/owner")
async def transfer_series(
    request: Request, series_id: str, body: TransferSeries
) -> dict[str, Any]:
    store = _store(request)
    target = await store.get_user(body.user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="User not found")
    if target["disabled"]:
        raise HTTPException(status_code=400, detail="That account is disabled.")
    if await store.get_series(series_id) is None:
        raise HTTPException(status_code=404, detail="Series not found")
    await store.set_series_owner(series_id, target["id"])
    return {"ok": True, "owner": public_user(target)}
