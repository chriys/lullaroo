"""Account administration from the command line.

    python -m api.admin_cli create-admin --email you@example.com [--name "You"]
    python -m api.admin_cli reset-link --email someone@example.com
    python -m api.admin_cli list-users

On the VPS run them inside the API container:

    docker compose exec api python -m api.admin_cli create-admin --email you@example.com

The password is asked twice without echo (or read from LULLAROO_ADMIN_PASSWORD).
The first admin also becomes the owner of every series created before accounts
existed.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys

from core.config import get_settings
from core.security import password_problem
from memory.accounts import AccountError, normalize_email
from memory.store import MemoryStore


def _ask_password() -> str:
    from_env = os.environ.get("LULLAROO_ADMIN_PASSWORD", "")
    if from_env:
        return from_env
    first = getpass.getpass("Password: ")
    if getpass.getpass("Repeat password: ") != first:
        sys.exit("The passwords do not match.")
    return first


def _studio_url(path: str) -> str:
    origins = get_settings().cors_origin_list
    base = origins[0].rstrip("/") if origins else "http://YOUR_SERVER"
    return f"{base}{path}"


async def _create_admin(store: MemoryStore, email: str, name: str) -> None:
    email = normalize_email(email)
    if await store.find_user_by_email(email):
        sys.exit(f"{email} already has an account. Use reset-link to set a new password.")
    password = _ask_password()
    problem = password_problem(password)
    if problem:
        sys.exit(problem)
    first = await store.count_users() == 0
    user = await store.create_user(email=email, password=password, name=name, role="admin")
    print(f"Admin account created for {email}.")
    if first:
        claimed = await store.claim_unowned_series(user["id"])
        if claimed:
            print(f"{claimed} existing series now belong to this account.")


async def _reset_link(store: MemoryStore, email: str) -> None:
    user = await store.find_user_by_email(email)
    if user is None:
        sys.exit(f"No account for {normalize_email(email)}.")
    _, token = await store.create_invite(
        created_by="cli",
        days=get_settings().invite_days,
        role=user["role"],
        user_id=user["id"],
    )
    print("Password reset link (single use):")
    print(_studio_url(f"/invite/{token}"))


async def _list_users(store: MemoryStore) -> None:
    users = await store.list_users()
    if not users:
        print("No accounts yet. Run create-admin first.")
    for user in users:
        state = "disabled" if user["disabled"] else "active"
        print(f"{user['email']:40} {user['role']:7} {state:9} {user['name']}")


async def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m api.admin_cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-admin", help="create an admin account")
    create.add_argument("--email", required=True)
    create.add_argument("--name", default="")
    reset = commands.add_parser("reset-link", help="print a password reset link")
    reset.add_argument("--email", required=True)
    commands.add_parser("list-users", help="list accounts")
    args = parser.parse_args(argv)

    store = MemoryStore(get_settings())
    await store.init()
    try:
        if args.command == "create-admin":
            await _create_admin(store, args.email, args.name)
        elif args.command == "reset-link":
            await _reset_link(store, args.email)
        else:
            await _list_users(store)
    except AccountError as exc:
        sys.exit(str(exc))
    finally:
        await store.close()


if __name__ == "__main__":
    asyncio.run(main())
