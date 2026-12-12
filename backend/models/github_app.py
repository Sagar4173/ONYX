"""Models for the GitHub App gate integration."""
from datetime import datetime
from typing import Optional

from beanie import Document
from pydantic import BaseModel, Field, field_validator
from pymongo import IndexModel

from models.gate import GatePolicy
from utils.datetime_utils import utc_now

DELIVERY_TTL_SECONDS = 7 * 24 * 60 * 60


def validate_check_name(value: str) -> str:
    """Return a normalized check name or raise ``ValueError``."""
    value = (value or "").strip()
    if not 1 <= len(value) <= 100:
        raise ValueError("Check name must be between 1 and 100 characters")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("Check name must not contain control characters")
    return value


def normalize_full_name(value: str) -> str:
    """Return a canonical lowercase ``owner/repo`` value."""
    value = (value or "").strip()
    if value.count("/") != 1:
        raise ValueError("Repository full name must be owner/repo")
    owner, repository = value.split("/", 1)
    if (
        not owner
        or not repository
        or any(char.isspace() for char in value)
        or owner in (".", "..")
        or repository in (".", "..")
    ):
        raise ValueError("Repository full name must be owner/repo")
    return f"{owner.lower()}/{repository.lower()}"


class GitHubInstallation(Document):
    """Metadata for one GitHub App installation. Tokens are never stored."""

    installation_id: int
    account_login: str
    account_type: str
    repository_selection: str
    suspended_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    class Settings:
        name = "github_installations"
        indexes = [
            IndexModel([("installation_id", 1)], unique=True),
        ]


class GitHubGateConfig(Document):
    """Server-side gate policy and check name for one project repository."""

    project_id: str
    installation_id: int
    repository_full_name: str
    enabled: bool = True
    policy: GatePolicy = Field(default_factory=GatePolicy)
    check_name: str = "ONYX Security Gate"
    created_by: Optional[str] = None
    updated_by: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("repository_full_name")
    @classmethod
    def _normalize_repository(cls, value: str) -> str:
        return normalize_full_name(value)

    @field_validator("check_name")
    @classmethod
    def _normalize_check_name(cls, value: str) -> str:
        return validate_check_name(value)

    class Settings:
        name = "github_gate_configs"
        indexes = [
            IndexModel([("project_id", 1)], unique=True),
            IndexModel([("repository_full_name", 1)], unique=True),
            IndexModel([("installation_id", 1)]),
        ]


class GitHubWebhookDelivery(Document):
    """Deduplication and audit record for one GitHub delivery."""

    delivery_id: str
    event: str
    action: Optional[str] = None
    status: str
    gate_id: Optional[str] = None
    attempts: int = 1
    received_at: datetime = Field(default_factory=utc_now)

    class Settings:
        name = "github_webhook_deliveries"
        indexes = [
            IndexModel([("delivery_id", 1)], unique=True),
            IndexModel(
                [("received_at", 1)], expireAfterSeconds=DELIVERY_TTL_SECONDS
            ),
        ]


class GitHubGateConfigRequest(BaseModel):
    """Body for PUT /api/github/gate-config/{project_id}."""

    installation_id: int
    repository_full_name: Optional[str] = None
    enabled: bool = True
    policy: GatePolicy = Field(default_factory=GatePolicy)
    check_name: str = "ONYX Security Gate"

    @field_validator("repository_full_name")
    @classmethod
    def _normalize_optional_repository(
        cls, value: Optional[str]
    ) -> Optional[str]:
        if value is None:
            return None
        return normalize_full_name(value)

    @field_validator("check_name")
    @classmethod
    def _normalize_check_name(cls, value: str) -> str:
        return validate_check_name(value)


class GitHubGateConfigResponse(BaseModel):
    project_id: str
    installation_id: int
    repository_full_name: str
    enabled: bool
    policy: GatePolicy
    check_name: str
    updated_at: datetime


class GitHubInstallationResponse(BaseModel):
    installation_id: int
    account_login: str
    account_type: str
    repository_selection: str
    suspended: bool
    updated_at: datetime
