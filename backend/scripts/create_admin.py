#!/usr/bin/env python3
"""Create the first ONYX administrator inside the backend container.

Run through deploy/oracle/scripts/create-admin.sh so the Compose environment
and backend.env are applied:

    ./deploy/oracle/scripts/create-admin.sh \
        --email admin@example.com \
        --username admin \
        --full-name "ONYX Administrator"

The password is prompted interactively. For automation, pass
--password-stdin and pipe the password on stdin.
"""

import argparse
import getpass
import os
import re
import sys
import uuid
from datetime import datetime, timezone

import bcrypt
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError

SPECIAL_CHARACTERS = set("!@#$%^&*()_+-=[]{}|;:,.<>?")


def fail(message: str) -> "None":
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def validate_email(value: str) -> str:
    email = value.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        fail(f"invalid email address: {value}")
    return email


def validate_username(value: str) -> str:
    username = value.strip().lower()
    if len(username) < 3 or len(username) > 50:
        fail("username must be between 3 and 50 characters")
    if not re.match(r"^[a-z0-9_-]+$", username):
        fail("username may only contain letters, numbers, hyphens, and underscores")
    return username


def validate_password(password: str) -> str:
    if len(password) < 8 or len(password) > 128:
        fail("password must be between 8 and 128 characters")
    checks = (
        any(c.isupper() for c in password),
        any(c.islower() for c in password),
        any(c.isdigit() for c in password),
        any(c in SPECIAL_CHARACTERS for c in password),
    )
    if not all(checks):
        fail(
            "password must contain an uppercase letter, a lowercase letter, "
            "a digit, and a special character"
        )
    return password


def read_password(password_stdin: bool) -> str:
    if password_stdin:
        password = sys.stdin.readline().rstrip("\n")
    else:
        password = getpass.getpass("Password: ")
        confirmation = getpass.getpass("Confirm password: ")
        if password != confirmation:
            fail("passwords do not match")
    return validate_password(password)


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an ONYX administrator")
    parser.add_argument("--email", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--full-name", required=True)
    parser.add_argument(
        "--password-stdin",
        action="store_true",
        help="read the password from stdin instead of prompting",
    )
    args = parser.parse_args()

    email = validate_email(args.email)
    username = validate_username(args.username)
    full_name = args.full_name.strip()
    if len(full_name) < 2 or len(full_name) > 100:
        fail("full name must be between 2 and 100 characters")

    mongodb_uri = os.environ.get("MONGODB_URI", "")
    if not mongodb_uri or "REPLACE_WITH" in mongodb_uri or "<" in mongodb_uri:
        fail("MONGODB_URI is missing or still a placeholder")
    database_name = os.environ.get("DATABASE_NAME", "onyx")

    password = read_password(args.password_stdin)
    hashed_password = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    try:
        client = MongoClient(mongodb_uri, serverSelectionTimeoutMS=15000)
        client.admin.command("ping")
        users = client[database_name].users

        if users.find_one({"role": "admin"}):
            fail(
                "an administrator already exists; use the admin UI to create or "
                "promote additional administrators"
            )
        if users.find_one({"email": email}):
            fail(f"a user with email {email} already exists")
        if users.find_one({"username": username}):
            fail(f"a user with username {username} already exists")

        now = datetime.now(timezone.utc)
        users.insert_one(
            {
                "_id": str(uuid.uuid4()),
                "email": email,
                "username": username,
                "full_name": full_name,
                "hashed_password": hashed_password,
                "auth_provider": "password",
                "role": "admin",
                "status": "active",
                "avatar_url": None,
                "organization": None,
                "department": None,
                "phone": None,
                "timezone": "UTC",
                "is_email_verified": True,
                "email_verification_token": None,
                "email_verification_expires": None,
                "password_reset_token": None,
                "password_reset_expires": None,
                "failed_login_attempts": 0,
                "locked_until": None,
                "last_login": None,
                "last_password_change": now,
                "two_factor_enabled": False,
                "two_factor_secret": None,
                "two_factor_backup_codes": [],
                "notification_preferences": {
                    "email_notifications": True,
                    "push_notifications": True,
                    "security_alerts": True,
                    "product_updates": False,
                    "marketing": False,
                },
                "settings": {},
                "project_permissions": [],
                "api_tokens": [],
                "created_at": now,
                "updated_at": now,
                "created_by": None,
                "last_updated_by": None,
            }
        )
    except DuplicateKeyError:
        fail("a user with that email or username already exists")
    except PyMongoError as exc:
        fail(f"MongoDB error: {exc}")
    finally:
        try:
            client.close()
        except UnboundLocalError:
            # Intentional fallback for this recoverable condition.
            pass

    print(f"Created administrator {email} ({username}).")
    print("Self-service registration can remain disabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
