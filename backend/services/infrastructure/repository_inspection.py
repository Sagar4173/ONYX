"""SSRF-safe repository inspection for source-first project setup."""
import asyncio
import logging
from typing import Any, Dict, Optional, Tuple
from urllib.parse import unquote, urlparse

from models.project import Project
from services.infrastructure.category_suggestion import suggest_category
from services.infrastructure.repository_credentials import (
    ResolvedCredential,
    canonical_github_repository,
    resolve_project_read_credential,
)
from services.integrations.github_oauth_client import (
    GitHubAuthError,
    GitHubOAuthClient,
    GitHubOAuthError,
    GitHubRateLimitError,
    GitHubUnavailableError,
)
from services.integrations.github_oauth_service import get_github_oauth_service
from utils.repo_branches import RepoAuthenticationRequiredError, list_remote_branches
from utils.repo_clone import RepoCloneError, validate_repo_url
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

_NETWORK_CUES = (
    "could not resolve",
    "name resolution",
    "failed to connect",
    "connection refused",
    "connection reset",
    "network is unreachable",
    "unable to access",
    "no route to host",
    "temporary failure in name resolution",
    "ssl",
    "tls",
)


def _credential_required(reason: str, provider: str) -> Dict[str, Any]:
    return {"status": "credential_required", "reason": reason, "provider": provider}


def _unreachable(reason: str) -> Dict[str, Any]:
    return {"status": "unreachable", "reason": reason}


def _ready(
    *,
    provider: str,
    visibility: str,
    credential_used: str,
    branch_result: Dict[str, Any],
    repository: Optional[Dict[str, Any]],
    category_suggestion: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "status": "ready",
        "provider": provider,
        "visibility": visibility,
        "credential_used": credential_used,
        "default_branch": branch_result.get("default_branch"),
        "branches": list(branch_result.get("branches") or []),
        "branches_truncated": bool(branch_result.get("branches_truncated", False)),
        "repository": repository,
        "category_suggestion": category_suggestion,
    }


def _github_unavailable_reason(exc: Exception) -> str:
    message = str(exc).lower()
    if "timed out" in message or "timeout" in message:
        return "timeout"
    return "provider_unavailable"


def _git_failure_reason(exc: Exception) -> str:
    message = str(exc).lower()
    if "timed out" in message or "timeout" in message:
        return "timeout"
    if any(cue in message for cue in _NETWORK_CUES):
        return "network"
    return "provider_unavailable"


def _credential_error_reason(source: str) -> str:
    if source == "github_connection":
        return "github_reconnect_required"
    if source == "none":
        return "authentication_required"
    return "access_denied"


def _repository_name_from_url(url: str) -> str:
    try:
        path = urlparse(url).path.rstrip("/")
    except ValueError:
        return ""
    segment = path.rsplit("/", 1)[-1] if path else ""
    if segment.endswith(".git"):
        segment = segment[:-4]
    return unquote(segment)


async def _resolve_credential(
    *,
    repository_url: str,
    explicit_token: Optional[str],
    project: Optional[Project],
    user_id: Optional[str],
    canonical: Optional[Tuple[str, str]],
) -> Tuple[ResolvedCredential, Optional[Dict[str, Any]]]:
    if explicit_token:
        return ResolvedCredential(token=explicit_token, source="explicit_token"), None

    if project is not None:
        stored_url = (getattr(project.repository, "url", "") or "").strip()
        if stored_url == repository_url:
            resolved = await resolve_project_read_credential(project)
            if resolved.issue:
                provider = "github" if canonical else "git"
                reason = (
                    "github_reconnect_required"
                    if resolved.issue == "github_reconnect_required"
                    else "access_denied"
                )
                return resolved, _credential_required(reason, provider)
            if resolved.token:
                return resolved, None

    if canonical and user_id:
        oauth_service = get_github_oauth_service()
        token, issue = await oauth_service.resolve_read_token(str(user_id))
        if token and not issue:
            return ResolvedCredential(token=token, source="github_connection"), None
        if issue:
            reason = (
                "github_reconnect_required"
                if issue == "github_reconnect_required"
                else "access_denied"
            )
            return (
                ResolvedCredential(token=None, source="github_connection", issue=issue),
                _credential_required(reason, "github"),
            )

    return ResolvedCredential(token=None, source="none"), None


async def _inspect_github(
    url: str,
    canonical: Tuple[str, str],
    resolved: ResolvedCredential,
    client: GitHubOAuthClient,
) -> Dict[str, Any]:
    owner, repo = canonical
    try:
        metadata = await client.get_repository(
            owner, repo, access_token=resolved.token
        )
    except GitHubRateLimitError:
        return _unreachable("rate_limited")
    except GitHubAuthError:
        return _credential_required(
            _credential_error_reason(resolved.source), "github"
        )
    except GitHubUnavailableError as exc:
        return _unreachable(_github_unavailable_reason(exc))
    except GitHubOAuthError:
        return _unreachable("provider_unavailable")

    if metadata is None:
        reason = (
            "authentication_required" if resolved.source == "none" else "access_denied"
        )
        return _credential_required(reason, "github")

    name = metadata.full_name.rsplit("/", 1)[-1] if metadata.full_name else repo
    topics = list(metadata.topics or [])
    repository = {
        "name": name,
        "full_name": metadata.full_name,
        "description": metadata.description,
        "language": metadata.language,
        "topics": topics,
        "is_private": bool(metadata.private),
    }
    suggestion = suggest_category(
        name=name,
        description=metadata.description,
        language=metadata.language,
        topics=topics,
    )

    try:
        branch_result = await asyncio.to_thread(
            list_remote_branches, url, resolved.token
        )
    except RepoAuthenticationRequiredError:
        return _credential_required(
            _credential_error_reason(resolved.source), "github"
        )
    except RepoCloneError as exc:
        return _unreachable(_git_failure_reason(exc))
    except Exception as exc:
        logger.warning(
            "Repository branch discovery failed: %s",
            scrub_text(str(exc), limit=300),
        )
        return _unreachable("provider_unavailable")

    return _ready(
        provider="github",
        visibility="private" if metadata.private else "public",
        credential_used=resolved.source,
        branch_result=branch_result,
        repository=repository,
        category_suggestion=suggestion.to_dict() if suggestion else None,
    )


async def _inspect_generic_git(
    url: str, resolved: ResolvedCredential
) -> Dict[str, Any]:
    try:
        branch_result = await asyncio.to_thread(
            list_remote_branches, url, resolved.token
        )
    except RepoAuthenticationRequiredError:
        if resolved.source == "none":
            return _credential_required("authentication_required", "git")
        return _credential_required("access_denied", "git")
    except RepoCloneError as exc:
        return _unreachable(_git_failure_reason(exc))
    except Exception as exc:
        logger.warning(
            "Repository branch discovery failed: %s",
            scrub_text(str(exc), limit=300),
        )
        return _unreachable("provider_unavailable")

    suggestion = suggest_category(name=_repository_name_from_url(url))
    return _ready(
        provider="git",
        visibility="private" if resolved.source != "none" else "public",
        credential_used=resolved.source,
        branch_result=branch_result,
        repository=None,
        category_suggestion=suggestion.to_dict() if suggestion else None,
    )


async def inspect_repository(
    repository_url: str,
    *,
    access_token: Optional[str] = None,
    project: Optional[Project] = None,
    user_id: Optional[str] = None,
    client: Optional[GitHubOAuthClient] = None,
) -> Dict[str, Any]:
    """Inspect a repository URL without exposing credentials or raw git errors."""
    url = (repository_url or "").strip()
    validate_repo_url(url)
    canonical = canonical_github_repository(url)
    resolved, terminal = await _resolve_credential(
        repository_url=url,
        explicit_token=(access_token or "").strip() or None,
        project=project,
        user_id=user_id,
        canonical=canonical,
    )
    if terminal is not None:
        return terminal
    if canonical is not None:
        return await _inspect_github(
            url, canonical, resolved, client or GitHubOAuthClient()
        )
    return await _inspect_generic_git(url, resolved)
