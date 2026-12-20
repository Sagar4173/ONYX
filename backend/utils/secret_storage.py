"""Versioned field encryption helpers for stored credentials."""
from typing import Optional

from services.infrastructure.encryption_service import encryption_service

ENCRYPTED_SECRET_PREFIX = "enc:v1:"
_UNDECRYPTABLE_MESSAGE = (
    "Stored secret could not be decrypted. Re-enter the credential."
)


class SecretStorageError(Exception):
    """Safe encryption failure; never includes secret material."""


def is_encrypted_secret(value: Optional[str]) -> bool:
    return isinstance(value, str) and value.startswith(ENCRYPTED_SECRET_PREFIX)


def encrypt_secret(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        token = encryption_service.encrypt(value)
    except Exception:
        raise SecretStorageError("Stored secret could not be encrypted.") from None
    if not token:
        raise SecretStorageError("Stored secret could not be encrypted.")
    return f"{ENCRYPTED_SECRET_PREFIX}{token}"


def decrypt_secret(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    if not is_encrypted_secret(value):
        # Legacy documents stored plaintext tokens before versioned storage.
        return value
    token = value[len(ENCRYPTED_SECRET_PREFIX) :]
    try:
        decrypted = encryption_service.decrypt(token)
    except Exception:
        raise SecretStorageError(_UNDECRYPTABLE_MESSAGE) from None
    return decrypted or None
