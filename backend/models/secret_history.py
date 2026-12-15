from datetime import datetime, timezone
from enum import Enum
from typing import List, Literal, Optional

from beanie import Document
from pydantic import BaseModel, Field
from pymongo import IndexModel

MAX_RESPONSE_EVENTS = 100


class SecretResponseStatus(str, Enum):
    """Human response state; detection state stays on SecretRecord.status."""

    NEEDS_REVIEW = "needs_review"
    CONFIRMED = "confirmed"
    ROTATED = "rotated"
    FALSE_POSITIVE = "false_positive"
    ACCEPTED_RISK = "accepted_risk"


class SecretResponseAction(str, Enum):
    CONFIRMED = "confirmed"
    ROTATED = "rotated"
    FALSE_POSITIVE = "false_positive"
    ACCEPTED_RISK = "accepted_risk"
    REOPENED = "reopened"
    EVIDENCE_ADDED = "evidence_added"
    DETECTED_AGAIN = "detected_again"


class SecretResponseEvent(BaseModel):
    """One append-only response timeline entry."""

    action: SecretResponseAction
    at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    actor_type: Literal["user", "system"] = "user"
    actor_id: Optional[str] = None
    actor_name: str = "ONYX"
    from_status: Optional[SecretResponseStatus] = None
    to_status: Optional[SecretResponseStatus] = None
    note: Optional[str] = None
    reference: Optional[str] = None
    owner: Optional[str] = None


class SecretRecord(Document):
    secret_hash: str = Field(..., description="Hashed secret fingerprint from detect-secrets")
    file_path: str = Field(..., description="File path where the secret was found")
    secret_type: str = Field(..., description="Type of secret (SecretKeyword, Password, etc.)")
    line_number: int = Field(default=0, description="Line number in file")
    severity: str = Field(default="high", description="Severity level")
    project_name: str = Field(..., description="Project/repository name")
    project_id: Optional[str] = Field(None, description="Authoritative project isolation key")
    user_id: Optional[str] = Field(None, description="Scan owner user ID")
    rule_id: str = Field(default="", description="Scanner rule ID for response guidance")
    scanner: str = Field(default="", description="Scanner that produced the finding")

    first_seen_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    last_seen_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    resolved_at: Optional[datetime] = Field(None, description="When the secret was resolved")

    scan_ids: List[str] = Field(default_factory=list, description="Scan IDs where this secret appeared")
    appearance_count: int = Field(default=1, description="Number of scans this secret appeared in")
    status: str = Field(default="active", description="active, resolved, dismissed")

    class Settings:
        name = "secret_history"
        indexes = [
            "secret_hash",
            "project_name",
            "status",
            "project_id",
            [("project_name", 1), ("status", 1)],
            [("project_name", 1), ("last_seen_at", -1)],
            [("secret_hash", 1), ("file_path", 1)],
            [("project_id", 1), ("status", 1)],
            [("project_id", 1), ("last_seen_at", -1)],
            [("project_id", 1), ("secret_hash", 1), ("file_path", 1)],
        ]


class SecretResponse(Document):
    """Human response attached one-to-one to a SecretRecord."""

    secret_record_id: str = Field(..., description="SecretRecord id this response belongs to")
    project_id: str = Field(..., description="Project isolation key")
    status: SecretResponseStatus = Field(default=SecretResponseStatus.NEEDS_REVIEW)
    owner: Optional[str] = Field(None, description="Latest rotation owner or risk owner")
    note: Optional[str] = Field(None, description="Latest evidence note")
    reference: Optional[str] = Field(None, description="Latest evidence URL")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    updated_by_name: Optional[str] = None
    revision: int = 0
    events: List[SecretResponseEvent] = Field(default_factory=list)

    class Settings:
        name = "secret_responses"
        indexes = [
            IndexModel([("secret_record_id", 1)], unique=True),
            IndexModel([("project_id", 1), ("status", 1)]),
            IndexModel([("project_id", 1), ("updated_at", -1)]),
        ]


class SecretTrendPoint(Document):
    project_name: str = Field(..., description="Project/repository name")
    project_id: Optional[str] = Field(None, description="Project isolation key")
    date: datetime = Field(..., description="Date of this data point")
    new_secrets: int = Field(default=0, description="Newly detected secrets in this period")
    resolved_secrets: int = Field(default=0, description="Resolved secrets in this period")
    total_active: int = Field(default=0, description="Total active secrets at this point")

    class Settings:
        name = "secret_trends"
        indexes = [
            "project_name",
            "date",
            "project_id",
            [("project_name", 1), ("date", -1)],
            [("project_id", 1), ("date", -1)],
        ]


__all__ = [
    "MAX_RESPONSE_EVENTS",
    "SecretRecord",
    "SecretResponse",
    "SecretResponseAction",
    "SecretResponseEvent",
    "SecretResponseStatus",
    "SecretTrendPoint",
]
