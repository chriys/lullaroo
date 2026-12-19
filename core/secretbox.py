"""Encryption for provider keys saved to an account.

Keys are encrypted with Fernet (AES + HMAC) before they reach the database,
so a copy of ``lullaroo.db`` alone does not reveal them.  The secret comes
from ``KEYS_SECRET`` or, when that is empty, from a file the studio creates
once in its data folder.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from core.config import Settings
from core.logging import get_logger

logger = get_logger("lullaroo.secretbox")

SECRET_FILE = ".keys_secret"


def _secret_file(settings: Settings) -> Path:
    return settings.resolved_data_dir / SECRET_FILE


def _load_secret(settings: Settings) -> bytes:
    configured = settings.keys_secret.get_secret_value().strip()
    if configured:
        return configured.encode()
    path = _secret_file(settings)
    if path.exists():
        return path.read_bytes().strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    secret = base64.urlsafe_b64encode(os.urandom(32))
    # Created readable by the studio's user only.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(secret)
    logger.info("Created the key-encryption secret in the data folder.")
    return secret


class SecretBox:
    def __init__(self, secret: bytes) -> None:
        # Any secret text becomes a valid 32-byte Fernet key.
        key = base64.urlsafe_b64encode(hashlib.sha256(secret).digest())
        self._fernet = Fernet(key)

    @classmethod
    def from_settings(cls, settings: Settings) -> SecretBox:
        return cls(_load_secret(settings))

    def seal(self, data: dict[str, Any]) -> str:
        return self._fernet.encrypt(json.dumps(data).encode()).decode()

    def open(self, token: str) -> dict[str, Any] | None:
        """The data, or None when it was sealed with another secret."""
        try:
            value = json.loads(self._fernet.decrypt(token.encode()))
        except (InvalidToken, ValueError):
            return None
        return value if isinstance(value, dict) else None
