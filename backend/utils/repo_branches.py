"""Discover remote branches and the default branch of a git repository."""
import logging
import os
import subprocess
from typing import Dict, List, Optional, Tuple

from config import settings
from utils.repo_clone import GitRepoCloner, RepoCloneError, validate_repo_url
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

_MAX_BRANCHES = 2000
_MAX_LOOKUP_TIMEOUT_SECONDS = 30
_LOOKUP_ERROR = (
    "Repository not found or access denied. Check the repository URL and access token."
)


class RepoAuthenticationRequiredError(RepoCloneError):
    """Git remote rejected anonymous or supplied credentials."""


_AUTH_FAILURE_CUES = (
    "authentication failed",
    "could not read username",
    "could not read password",
    "terminal prompts disabled",
    "repository not found",
    "not found",
    "access denied",
    "permission denied",
    "invalid username or token",
    "invalid username or password",
    "http basic: access denied",
    "returned error: 401",
    "returned error: 403",
    "error: 401",
    "error: 403",
    "support for password authentication was removed",
)


def _looks_like_auth_failure(stderr: str) -> bool:
    lowered = (stderr or "").lower()
    return any(cue in lowered for cue in _AUTH_FAILURE_CUES)


def _sanitize_branch_name(value: str) -> Optional[str]:
    """Reject empty, option-like, and control-character branch names."""
    branch = value.strip()
    if not branch or len(branch) > 255 or branch.startswith("-"):
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in branch):
        return None
    return branch


def parse_ls_remote_branches(
    output: str,
) -> Tuple[Optional[str], List[str], bool]:
    """Parse ``git ls-remote --symref`` output into a branch tuple.

    Returns ``(default_branch, branches, truncated)``. The default branch is
    returned first, followed by remaining branch names in sorted order so the
    selector order is stable across lookups.
    """
    default_branch: Optional[str] = None
    branch_names = set()

    for raw_line in (output or "").splitlines():
        line = raw_line.strip("\r\n")
        if not line:
            continue
        if line.startswith("ref:"):
            parts = line.split("\t", 1)
            if len(parts) != 2 or parts[1].strip() != "HEAD":
                continue
            ref = parts[0][4:].strip()
            if not ref.startswith("refs/heads/"):
                continue
            branch = _sanitize_branch_name(ref[len("refs/heads/") :])
            if branch:
                default_branch = branch
            continue

        if "\t" not in line:
            continue
        _sha, ref = line.split("\t", 1)
        ref = ref.strip()
        if not ref.startswith("refs/heads/"):
            continue
        branch = _sanitize_branch_name(ref[len("refs/heads/") :])
        if branch:
            branch_names.add(branch)

    if default_branch:
        branch_names.add(default_branch)
        ordered = [default_branch] + sorted(
            name for name in branch_names if name != default_branch
        )
    else:
        ordered = sorted(branch_names)

    truncated = len(ordered) > _MAX_BRANCHES
    return default_branch, ordered[:_MAX_BRANCHES], truncated


def list_remote_branches(
    repo_url: str, token: Optional[str] = None
) -> Dict[str, object]:
    """Return ``{default_branch, branches, branches_truncated}`` for a remote URL.

    Uses the same URL validation and credential-isolation rules as cloning.
    Empty repositories return no branches instead of raising. Errors are
    sanitized so credentials and raw git diagnostics never reach the client.
    """
    url = (repo_url or "").strip()
    validate_repo_url(url)
    clone_env = GitRepoCloner._clone_environment(
        url, token or None, follow_redirects=False
    )
    env = {**os.environ, **clone_env}
    timeout = min(
        max(int(settings.git_clone_timeout), 1), _MAX_LOOKUP_TIMEOUT_SECONDS
    )
    command = [
        "git",
        "ls-remote",
        "--symref",
        "--",
        url,
        "HEAD",
        "refs/heads/*",
    ]

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise RepoCloneError(
            f"Repository branch lookup timed out after {timeout} seconds"
        ) from None
    except FileNotFoundError:
        raise RepoCloneError("Git is not available on the server") from None
    except OSError as exc:
        raise RepoCloneError(
            f"Repository branch lookup failed: {scrub_text(str(exc), limit=200)}"
        ) from None

    if completed.returncode != 0:
        logger.warning(
            "Remote branch lookup failed: %s",
            scrub_text(completed.stderr or "", limit=500),
        )
        if _looks_like_auth_failure(completed.stderr or ""):
            raise RepoAuthenticationRequiredError(_LOOKUP_ERROR)
        raise RepoCloneError(_LOOKUP_ERROR)

    default_branch, branches, branches_truncated = parse_ls_remote_branches(
        completed.stdout or ""
    )

    return {
        "default_branch": default_branch or (branches[0] if branches else None),
        "branches": branches,
        "branches_truncated": branches_truncated,
    }
