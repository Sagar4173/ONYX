"""Optional read-only GitHub OAuth connection models."""
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional

from beanie import Document
from pydantic import Field
from pymongo import IndexModel


class GitHubConnectionStatus(str, Enum):
    ACTIVE = "active"
    NEEDS_REAUTHORIZATION = "needs_reauthorization"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class GitHubConnection(Document):
    user_id: str
    github_user_id: str
    login: str
    avatar_url: Optional[str] = None
    status: GitHubConnectionStatus = GitHubConnectionStatus.ACTIVE
    encrypted_access_token: str = Field(..., repr=False)
    encrypted_refresh_token: Optional[str] = Field(default=None, repr=False)
    access_token_expires_at: Optional[datetime] = None
    refresh_token_expires_at: Optional[datetime] = None
    scopes: List[str] = Field(default_factory=list)
    connected_at: datetime = Field(default_factory=_utc_now)
    updated_at: datetime = Field(default_factory=_utc_now)
    last_refreshed_at: Optional[datetime] = None
    refresh_version: int = 0
    refresh_lease_owner: Optional[str] = Field(default=None, repr=False)
    refresh_lease_expires_at: Optional[datetime] = None

    class Settings:
        name = "github_connections"
        indexes = [IndexModel([("user_id", 1)], unique=True)]


class GitHubOAuthState(Document):
    state_hash: str
    browser_nonce_hash: str = Field(..., repr=False)
    user_id: str
    return_to: str
    encrypted_code_verifier: str = Field(..., repr=False)
    created_at: datetime = Field(default_factory=_utc_now)
    expires_at: datetime

    class Settings:
        name = "github_oauth_states"
        indexes = [
            IndexModel([("state_hash", 1)], unique=True),
            IndexModel([("expires_at", 1)], expireAfterSeconds=0),
        ]
