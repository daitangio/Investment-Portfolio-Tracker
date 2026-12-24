"""Encryption of broker credentials at rest."""
from __future__ import annotations

import base64
import hashlib
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from config import get_settings, require_strong_secret

LEGACY_KEY_ID = "default"  # plaintext, written before credentials were encrypted
KEY_ID = "fernet-v1"


class CredentialError(Exception):
    """A stored credential cannot be used; the message is safe to show to the user."""


def _fernet() -> Fernet:
    secret = require_strong_secret("ENCRYPTION_KEY", get_settings().encryption_key)
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


def encrypt_secret(value: str) -> bytes:
    return _fernet().encrypt(value.encode())


def decrypt_secret(value: Optional[bytes], key_id: str) -> str:
    if not value:
        return ""
    if key_id != KEY_ID:
        raise CredentialError(
            "Stored credentials are not encrypted yet. "
            "Run the database migration (python -m alembic upgrade head, see the README)."
        )
    try:
        return _fernet().decrypt(value).decode()
    except InvalidToken:
        raise CredentialError(
            "Stored credentials cannot be decrypted with the current ENCRYPTION_KEY. "
            "Reconnect the account."
        ) from None
