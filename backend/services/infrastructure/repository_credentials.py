"""Single repository credential resolver for all read and write paths."""
import re
from dataclasses import dataclass
from typing import Optional, Tuple
from urllib.parse import unquote, urlparse

from models.project import CredentialSource, Project
from services.integrations.github_oauth_service import get_github_oauth_service
from utils.secret_storage import SecretStorageError, decrypt_secret

INVALID_STORED_TOKEN_MESSAGE = (
    "Stored project token could not be decrypted. Update the project token and try again."
)
WRITE_READ_ONLY_MESSAGE = (
    "Connect GitHub is read-only. Add a project access token to enable this operation."
)
RECONNECT_REQUIRED_MESSAGE = (
    "Reconnect GitHub or add a project access token to continue."
)

_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class RepositoryCredentialError(Exception):
    """Safe credential failure; never includes secret material."""


@dataclass(frozen=True)
class ResolvedCredential:
    token: Optional[str]
    source: str = "none"
    issue: Optional[str] = None


def canonical_github_repository(url: str) -> Optional[Tuple[str, str]]:
    """Return (owner, repo) only for strict https://github.com/owner/repo URLs."""
    raw = (url or "").strip()
    if not raw:
        return None
    try:
        parsed = urlparse(raw)
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme.lower() != "https" or (parsed.hostname or "").lower() != "github.com":
        return None
    if parsed.username or parsed.password or port is not None:
        return None
    if parsed.query or parsed.fragment:
        return None
    path = parsed.path.rstrip("/")
    if not path.startswith("/"):
        return None
    parts = path[1:].split("/")
    if len(parts) != 2:
        return None
    owner = unquote(parts[0])
    repo = unquote(parts[1])
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not owner or not repo or owner in (".", "..") or repo in (".", ".."):
        return None
    if not _SEGMENT_RE.fullmatch(owner) or not _SEGMENT_RE.fullmatch(repo):
        return None
    if owner.startswith("-") or repo.startswith("-"):
        return None
    return owner, repo


def is_canonical_github_url(url: str) -> bool:
    return canonical_github_repository(url) is not None


def effective_credential_source(project: Project) -> CredentialSource:
    repository = getattr(project, "repository", None)
    if repository is None:
        return CredentialSource.NONE
    getter = getattr(repository, "effective_credential_source", None)
    if callable(getter):
        return getter()
    raw_source = getattr(repository, "credential_source", CredentialSource.NONE)
    try:
        source = CredentialSource(raw_source)
    except ValueError:
        source = CredentialSource.NONE
    if source != CredentialSource.NONE:
        return source
    return (
        CredentialSource.TOKEN
        if getattr(repository, "access_token", None)
        else CredentialSource.NONE
    )


def _saved_token(project: Project) -> Optional[str]:
    stored = getattr(getattr(project, "repository", None), "access_token", None)
    if not stored:
        return None
    try:
        return decrypt_secret(stored)
    except SecretStorageError:
        raise RepositoryCredentialError(INVALID_STORED_TOKEN_MESSAGE) from None


async def resolve_project_read_credential(
    project: Project, explicit_token: Optional[str] = None
) -> ResolvedCredential:
    if explicit_token:
        return ResolvedCredential(token=explicit_token, source="explicit_token")
    source = effective_credential_source(project)
    if source == CredentialSource.TOKEN:
        token = _saved_token(project)
        if token:
            return ResolvedCredential(token=token, source="saved_token")
        return ResolvedCredential(token=None, source="none")
    if source == CredentialSource.GITHUB_CONNECTION:
        url = getattr(getattr(project, "repository", None), "url", "")
        if not is_canonical_github_url(url):
            return ResolvedCredential(token=None, source="none")
        owner_id = getattr(project, "owner_id", None)
        if not owner_id:
            return ResolvedCredential(
                token=None,
                source="github_connection",
                issue="github_reconnect_required",
            )
        token, issue = await get_github_oauth_service().resolve_read_token(str(owner_id))
        if token and not issue:
            return ResolvedCredential(token=token, source="github_connection")
        return ResolvedCredential(
            token=None,
            source="github_connection",
            issue=issue or "github_reconnect_required",
        )
    return ResolvedCredential(token=None, source="none")


async def resolve_project_write_credential(
    project: Project, explicit_token: Optional[str] = None
) -> ResolvedCredential:
    if explicit_token:
        return ResolvedCredential(token=explicit_token, source="explicit_token")
    source = effective_credential_source(project)
    if source == CredentialSource.GITHUB_CONNECTION:
        raise RepositoryCredentialError(WRITE_READ_ONLY_MESSAGE)
    if source == CredentialSource.TOKEN:
        token = _saved_token(project)
        if token:
            return ResolvedCredential(token=token, source="saved_token")
    return ResolvedCredential(token=None, source="none")
