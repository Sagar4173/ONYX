from tests.secret_fixtures import synthetic
import logging

import pytest

from services.infrastructure.encryption_service import EncryptionService
from utils import secret_storage
from utils.secret_storage import (
    ENCRYPTED_SECRET_PREFIX,
    SecretStorageError,
    decrypt_secret,
    encrypt_secret,
    is_encrypted_secret,
)


@pytest.fixture(autouse=True)
def _isolated_encryption(monkeypatch):
    service = EncryptionService(key="unit-test-secret-key-for-storage")
    monkeypatch.setattr(secret_storage, "encryption_service", service)


def test_round_trip_uses_versioned_prefix_and_hides_plaintext():
    token = synthetic('ghp_s', 'uper_', 'secre', 't_pro', 'ject_', 'token')
    encrypted = encrypt_secret(token)

    assert encrypted is not None
    assert encrypted.startswith(ENCRYPTED_SECRET_PREFIX)
    assert token not in encrypted
    assert is_encrypted_secret(encrypted) is True
    assert decrypt_secret(encrypted) == token


def test_empty_and_none_values_are_preserved_as_none():
    assert encrypt_secret(None) is None
    assert encrypt_secret("") is None
    assert decrypt_secret(None) is None
    assert decrypt_secret("") is None
    assert is_encrypted_secret(None) is False


def test_legacy_plaintext_is_accepted_unchanged():
    assert decrypt_secret("legacy-plaintext-token") == "legacy-plaintext-token"
    assert is_encrypted_secret("legacy-plaintext-token") is False


def test_undecryptable_value_raises_safe_error_without_ciphertext_or_logs(caplog):
    bad = ENCRYPTED_SECRET_PREFIX + "not-a-valid-fernet-token-secret-value"
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(SecretStorageError) as excinfo:
            decrypt_secret(bad)

    message = str(excinfo.value)
    assert message == "Stored secret could not be decrypted. Re-enter the credential."
    assert "not-a-valid-fernet-token-secret-value" not in message
    assert "not-a-valid-fernet-token-secret-value" not in caplog.text
