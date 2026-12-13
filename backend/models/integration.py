"""Persisted Jira connections and finding-to-issue links."""

from datetime import datetime, timezone
from typing import Optional

from beanie import Document
from pydantic import Field
from pymongo import IndexModel


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class JiraConnection(Document):
    user_id: str
    site_url: str
    email: str
    api_token_encrypted: str = Field(..., repr=False)
    default_project_key: Optional[str] = None
    default_issue_type: str = "Task"
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
    last_verified_at: Optional[datetime] = None
    last_verified_status: Optional[str] = None

    class Settings:
        name = "jira_connections"
        indexes = [
            IndexModel([("user_id", 1)], unique=True),
        ]


class JiraIssueLink(Document):
    user_id: str
    provider: str = "jira"
    scan_id: str
    finding_id: str
    project_key: str
    issue_key: Optional[str] = None
    issue_url: Optional[str] = None
    status: str = "created"
    created_at: datetime = Field(default_factory=_utcnow)
    pending_expires_at: Optional[datetime] = None

    class Settings:
        name = "jira_issue_links"
        indexes = [
            IndexModel(
                [("user_id", 1), ("provider", 1), ("scan_id", 1), ("finding_id", 1)],
                unique=True,
            ),
            # TTL cleanup for abandoned reservations. Completed links clear this
            # field, and MongoDB ignores non-date/missing values.
            IndexModel(
                [("pending_expires_at", 1)],
                expireAfterSeconds=0,
            ),
        ]
