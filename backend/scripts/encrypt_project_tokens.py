#!/usr/bin/env python3
"""Encrypt legacy plaintext project repository tokens in MongoDB.

The migration is idempotent: documents whose token already starts with the
``enc:v1:`` prefix are left untouched. Token values, ciphertext, and database
connection URIs are never printed or logged; only aggregate counts and safe
error categories are reported.

Run from the backend directory:

    python scripts/encrypt_project_tokens.py --dry-run
    python scripts/encrypt_project_tokens.py --apply

Environment:
- MONGODB_URI (required, must not contain REPLACE_WITH)
- DATABASE_NAME (required)
"""
import argparse
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from pymongo import MongoClient
from pymongo.errors import PyMongoError

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

ENCRYPTED_SECRET_PREFIX = "enc:v1:"
CREDENTIAL_SOURCE_TOKEN = "token"


def migrate_plaintext_tokens(
    collection: Any,
    *,
    apply: bool,
    encrypt: Optional[Callable[[str], Optional[str]]] = None,
) -> Dict[str, int]:
    """Encrypt legacy plaintext repository tokens; return aggregate counts."""
    counts = {
        "scanned": 0,
        "plaintext": 0,
        "encrypted": 0,
        "already_encrypted": 0,
        "without_token": 0,
        "conflicts": 0,
    }
    if apply and encrypt is None:
        from utils.secret_storage import encrypt_secret

        encrypt = encrypt_secret

    cursor = collection.find({}, {"repository.access_token": 1})
    for project in cursor:
        counts["scanned"] += 1
        repository = project.get("repository")
        if not isinstance(repository, dict):
            counts["without_token"] += 1
            continue
        token = repository.get("access_token")
        if not isinstance(token, str) or not token.strip():
            counts["without_token"] += 1
            continue
        if token.startswith(ENCRYPTED_SECRET_PREFIX):
            counts["already_encrypted"] += 1
            continue

        counts["plaintext"] += 1
        if not apply:
            continue

        encrypted = encrypt(token) if encrypt is not None else None
        if not encrypted:
            raise RuntimeError("Token encryption failed")
        result = collection.update_one(
            {"_id": project["_id"], "repository.access_token": token},
            {
                "$set": {
                    "repository.access_token": encrypted,
                    "repository.credential_source": CREDENTIAL_SOURCE_TOKEN,
                }
            },
        )
        if result.modified_count == 1:
            counts["encrypted"] += 1
        else:
            counts["conflicts"] += 1
    return counts


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Encrypt legacy plaintext project repository tokens"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Report counts without writing (default)",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Encrypt plaintext tokens and set credential_source=token",
    )
    args = parser.parse_args(argv)

    mongodb_uri = os.environ.get("MONGODB_URI", "").strip()
    if not mongodb_uri or "REPLACE_WITH" in mongodb_uri:
        print(
            "ERROR: MONGODB_URI is required and must not be a placeholder",
            file=sys.stderr,
        )
        return 1
    database_name = os.environ.get("DATABASE_NAME", "").strip()
    if not database_name:
        print("ERROR: DATABASE_NAME is required", file=sys.stderr)
        return 1

    apply = bool(args.apply)
    client = None
    try:
        client = MongoClient(mongodb_uri, serverSelectionTimeoutMS=15000)
        client.admin.command("ping")
        counts = migrate_plaintext_tokens(
            client[database_name].projects, apply=apply
        )
    except PyMongoError as exc:
        print(
            f"ERROR: MongoDB operation failed: {type(exc).__name__}",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(
            f"ERROR: Token migration failed: {type(exc).__name__}",
            file=sys.stderr,
        )
        return 1
    finally:
        if client is not None:
            client.close()

    print(f"Mode: {'apply' if apply else 'dry-run'}")
    print(f"Scanned projects: {counts['scanned']}")
    print(f"Plaintext tokens: {counts['plaintext']}")
    if apply:
        print(f"Encrypted tokens: {counts['encrypted']}")
        print(f"Concurrent update conflicts: {counts['conflicts']}")
    else:
        print(f"Would encrypt tokens: {counts['plaintext']}")
    print(f"Already encrypted tokens: {counts['already_encrypted']}")
    print(f"Projects without token: {counts['without_token']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
