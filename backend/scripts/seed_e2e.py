#!/usr/bin/env python3
"""Reset and seed an isolated ONYX database for E2E tests.

Safety rules:
- DATABASE_NAME must end with ``_e2e``.
- The script refuses to run when ENVIRONMENT is ``production``.

Run from the backend directory before starting the API:

    python scripts/seed_e2e.py --reset

Environment:
- MONGODB_URI (required)
- DATABASE_NAME (required, e.g. onyx_e2e)
- E2E_EMAIL, E2E_USERNAME, E2E_PASSWORD
- E2E_PROJECT_NAME, E2E_REPO_URL, E2E_REPO_BRANCH
"""

import argparse
import os
import sys
import uuid
from datetime import datetime, timezone

import bcrypt
from pymongo import MongoClient
from pymongo.errors import PyMongoError

DEFAULT_EMAIL = "e2e@onyx-e2e.dev"
DEFAULT_USERNAME = "e2e_user"
DEFAULT_PASSWORD = "E2ePassword123!"
DEFAULT_PROJECT_NAME = "E2E Demo App"
DEFAULT_REPO_URL = "https://github.com/onyx-e2e/demo-app.git"
DEFAULT_REPO_BRANCH = "main"


def fail(message: str) -> "None":
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def now() -> datetime:
    return datetime.now(timezone.utc)


def build_user(email: str, username: str, password: str) -> dict:
    timestamp = now()
    return {
        "_id": str(uuid.uuid4()),
        "email": email,
        "username": username,
        "full_name": "E2E Test User",
        "hashed_password": bcrypt.hashpw(
            password.encode("utf-8"), bcrypt.gensalt()
        ).decode("utf-8"),
        "auth_provider": "password",
        "role": "security_manager",
        "status": "active",
        "avatar_url": None,
        "organization": "ONYX E2E",
        "department": "Quality Engineering",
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
        "last_password_change": timestamp,
        "two_factor_enabled": False,
        "two_factor_secret": None,
        "two_factor_backup_codes": [],
        "notification_preferences": {
            "email_notifications": False,
            "push_notifications": True,
            "security_alerts": True,
            "product_updates": False,
            "marketing": False,
        },
        "settings": {},
        "project_permissions": [],
        "api_tokens": [],
        "created_at": timestamp,
        "updated_at": timestamp,
        "created_by": None,
        "last_updated_by": None,
    }


def build_project(owner_id: str) -> dict:
    timestamp = now()
    return {
        # Project.id is a Beanie PydanticObjectId, so omit _id and let MongoDB
        # generate a valid ObjectId on insert.
        "name": os.environ.get("E2E_PROJECT_NAME", DEFAULT_PROJECT_NAME),
        "description": "Deterministic project seeded for authenticated E2E coverage.",
        "category": "web_application",
        "priority": "high",
        "status": "active",
        "repository": {
            "url": os.environ.get("E2E_REPO_URL", DEFAULT_REPO_URL),
            "branch": os.environ.get("E2E_REPO_BRANCH", DEFAULT_REPO_BRANCH),
            "access_token": None,
            "scan_paths": ["/"],
            "exclude_paths": [],
        },
        "scan_config": {
            "enabled_scanners": ["sast", "secrets", "sca"],
            "scan_schedule": None,
            "auto_scan_on_push": False,
            "scan_timeout_minutes": 10,
            "fail_on_critical": False,
        },
        "owner_id": owner_id,
        "team_members": [],
        "tags": ["e2e", "seeded"],
        "custom_fields": {},
        "stats": {
            "total_scans": 0,
            "last_scan_date": None,
            "critical_vulnerabilities": 0,
            "high_vulnerabilities": 0,
            "medium_vulnerabilities": 0,
            "low_vulnerabilities": 0,
            "security_score": 0.0,
            "compliance_score": 0.0,
            "last_updated": timestamp,
        },
        "created_at": timestamp,
        "updated_at": timestamp,
        "created_by": owner_id,
        "updated_by": owner_id,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the ONYX E2E database")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="drop the E2E database before seeding (only *_e2e names allowed)",
    )
    args = parser.parse_args()

    mongodb_uri = os.environ.get("MONGODB_URI", "")
    if not mongodb_uri or "REPLACE_WITH" in mongodb_uri:
        fail("MONGODB_URI is missing or still a placeholder")

    database_name = os.environ.get("DATABASE_NAME", "onyx")
    if not database_name.endswith("_e2e"):
        fail(
            f"refusing to seed database {database_name!r}; "
            "DATABASE_NAME must end with '_e2e'"
        )
    if os.environ.get("ENVIRONMENT", "").lower() == "production":
        fail("refusing to seed an E2E database while ENVIRONMENT=production")

    email = os.environ.get("E2E_EMAIL", DEFAULT_EMAIL).strip().lower()
    username = os.environ.get("E2E_USERNAME", DEFAULT_USERNAME).strip().lower()
    password = os.environ.get("E2E_PASSWORD", DEFAULT_PASSWORD)
    project_name = os.environ.get("E2E_PROJECT_NAME", DEFAULT_PROJECT_NAME)

    client = MongoClient(mongodb_uri, serverSelectionTimeoutMS=15000)
    try:
        client.admin.command("ping")
        db = client[database_name]

        if args.reset:
            client.drop_database(database_name)
            print(f"Dropped E2E database {database_name}")

        user = build_user(email, username, password)
        existing_user = db.users.find_one({"email": email})
        if existing_user:
            user["_id"] = existing_user["_id"]
            db.users.replace_one({"_id": existing_user["_id"]}, user)
        else:
            db.users.insert_one(user)

        project = build_project(user["_id"])
        existing_project = db.projects.find_one(
            {"name": project_name, "owner_id": user["_id"]}
        )
        if existing_project:
            project["_id"] = existing_project["_id"]
            db.projects.replace_one({"_id": existing_project["_id"]}, project)
        else:
            db.projects.insert_one(project)

        print(f"Seeded E2E database {database_name}")
        print(f"  user:    {email} ({username})")
        print(f"  project: {project_name}")
    except PyMongoError as exc:
        fail(f"MongoDB error: {exc}")
    finally:
        client.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
