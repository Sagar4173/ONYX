"""Safety and idempotency tests for the project token encryption script."""
from tests.secret_fixtures import synthetic, literal
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "encrypt_project_tokens.py"
)


def _load_script():
    spec = importlib.util.spec_from_file_location(
        "encrypt_project_tokens_under_test", SCRIPT
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeResult:
    def __init__(self, modified_count):
        self.modified_count = modified_count


class FakeCollection:
    def __init__(self, documents, *, force_conflict=False):
        self.documents = [
            {"_id": doc["_id"], "repository": dict(doc.get("repository") or {})}
            for doc in documents
        ]
        self.force_conflict = force_conflict
        self.updates = []

    def find(self, query, projection=None):
        return [dict(doc) for doc in self.documents]

    def update_one(self, filter_doc, update_doc):
        self.updates.append((filter_doc, update_doc))
        if self.force_conflict:
            return FakeResult(0)
        for doc in self.documents:
            repo = doc.get("repository") or {}
            if (
                doc["_id"] == filter_doc["_id"]
                and repo.get("access_token")
                == filter_doc["repository.access_token"]
            ):
                fields = update_doc["$set"]
                doc["repository"]["access_token"] = fields[
                    "repository.access_token"
                ]
                doc["repository"]["credential_source"] = fields[
                    "repository.credential_source"
                ]
                return FakeResult(1)
        return FakeResult(0)


def test_dry_run_counts_plaintext_without_writing_or_printing_secret():
    script = _load_script()
    collection = FakeCollection(
        [
            {
                "_id": "p1",
                "repository": {"access_token": synthetic('ghp_p', 'laint', 'ext_s', 'ecret')},
            },
            {
                "_id": "p2",
                "repository": {"access_token": synthetic('enc:v', '1:alr', 'eady-', 'encry', 'pted')},
            },
            {"_id": "p3", "repository": {"access_token": literal(None)}},
            {"_id": "p4", "repository": {"credential_source": "none"}},
        ]
    )

    counts = script.migrate_plaintext_tokens(collection, apply=False)

    assert counts == {
        "scanned": 4,
        "plaintext": 1,
        "encrypted": 0,
        "already_encrypted": 1,
        "without_token": literal(2),
        "conflicts": 0,
    }
    assert collection.updates == []
    assert "ghp_plaintext_secret" not in repr(counts)


def test_apply_encrypts_plaintext_and_sets_token_source():
    from utils.secret_storage import decrypt_secret

    script = _load_script()
    collection = FakeCollection(
        [
            {
                "_id": "p1",
                "repository": {"access_token": synthetic('ghp_p', 'laint', 'ext_s', 'ecret')},
            }
        ]
    )

    counts = script.migrate_plaintext_tokens(collection, apply=True)

    assert counts["encrypted"] == 1
    assert counts["conflicts"] == 0
    stored = collection.documents[0]["repository"]
    assert stored["access_token"].startswith("enc:v1:")
    assert "ghp_plaintext_secret" not in stored["access_token"]
    assert stored["credential_source"] == "token"
    assert decrypt_secret(stored["access_token"]) == "ghp_plaintext_secret"


def test_second_run_is_idempotent():
    script = _load_script()
    collection = FakeCollection(
        [
            {
                "_id": "p1",
                "repository": {"access_token": synthetic('ghp_p', 'laint', 'ext_s', 'ecret')},
            }
        ]
    )

    first = script.migrate_plaintext_tokens(collection, apply=True)
    second = script.migrate_plaintext_tokens(collection, apply=True)

    assert first["encrypted"] == 1
    assert second == {
        "scanned": 1,
        "plaintext": 0,
        "encrypted": 0,
        "already_encrypted": 1,
        "without_token": literal(0),
        "conflicts": 0,
    }
    assert len(collection.updates) == 1


def test_concurrent_update_is_reported_as_conflict_without_retry():
    script = _load_script()
    collection = FakeCollection(
        [
            {
                "_id": "p1",
                "repository": {"access_token": synthetic('ghp_p', 'laint', 'ext_s', 'ecret')},
            }
        ],
        force_conflict=True,
    )

    counts = script.migrate_plaintext_tokens(collection, apply=True)

    assert counts["plaintext"] == 1
    assert counts["encrypted"] == 0
    assert counts["conflicts"] == 1
    assert len(collection.updates) == 1
    assert (
        collection.updates[0][0]["repository.access_token"]
        == "ghp_plaintext_secret"
    )


def _run_script(env_overrides):
    env = dict(os.environ)
    for key in ("MONGODB_URI", "DATABASE_NAME"):
        env.pop(key, None)
    env.update(env_overrides)
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


def test_cli_refuses_missing_mongodb_uri(tmp_path):
    result = _run_script({})

    assert result.returncode == 1
    assert "MONGODB_URI" in result.stderr


def test_cli_refuses_missing_database_name(tmp_path):
    result = _run_script({"MONGODB_URI": "mongodb://localhost:27017"})

    assert result.returncode == 1
    assert "DATABASE_NAME" in result.stderr


def test_cli_reports_counts_without_printing_token(monkeypatch, capsys):
    script = _load_script()
    collection = FakeCollection(
        [
            {
                "_id": "p1",
                "repository": {"access_token": synthetic('ghp_p', 'laint', 'ext_s', 'ecret')},
            }
        ]
    )

    class FakeDatabase:
        projects = collection

    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.admin = MagicMock()
            self.admin.command.return_value = {"ok": 1}

        def __getitem__(self, name):
            return FakeDatabase()

        def close(self):
            return None

    monkeypatch.setenv("MONGODB_URI", "mongodb://example.invalid/onyx")
    monkeypatch.setenv("DATABASE_NAME", "onyx")
    monkeypatch.setattr(script, "MongoClient", FakeClient)

    assert script.main(["--apply"]) == 0
    output = capsys.readouterr().out
    assert "Mode: apply" in output
    assert "Encrypted tokens: 1" in output
    assert "ghp_plaintext_secret" not in output
