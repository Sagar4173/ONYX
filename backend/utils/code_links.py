"""Build safe, credential-free source links for findings."""
from typing import Optional
from urllib.parse import quote, urlparse

from utils.url_redaction import strip_url_credentials


def _clean_relative_path(file_path: object) -> Optional[str]:
    raw = str(file_path or "").replace("\\", "/").strip().lstrip("/")
    if not raw:
        return None
    parts = []
    for part in raw.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            return None
        parts.append(part)
    return "/".join(parts) if parts else None


def source_file_url(
    repository_url: object,
    ref: object,
    file_path: object,
    line_number: object = None,
) -> Optional[str]:
    """Return a host-aware URL to a file (and line) in the scanned revision."""
    if not repository_url:
        return None
    try:
        raw_url = strip_url_credentials(str(repository_url).strip())
        parsed = urlparse(raw_url)
    except Exception:
        return None
    if (
        parsed.scheme.lower() not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        return None
    repo_path = parsed.path.rstrip("/")
    if repo_path.endswith(".git"):
        repo_path = repo_path[:-4]
    if not repo_path or repo_path == "/":
        return None
    clean_path = _clean_relative_path(file_path)
    if not clean_path:
        return None

    clean_ref = str(ref or "").strip() or "main"
    if clean_ref.lower() in ("pending", "unknown"):
        clean_ref = "main"
    encoded_ref = "/".join(
        quote(segment, safe="") for segment in clean_ref.split("/")
    )
    encoded_path = "/".join(
        quote(segment, safe="") for segment in clean_path.split("/")
    )
    host = (parsed.hostname or "").lower()
    base = f"{parsed.scheme.lower()}://{parsed.netloc}{repo_path}"
    if "gitlab" in host:
        url = f"{base}/-/blob/{encoded_ref}/{encoded_path}"
        fragment = "L"
    elif "bitbucket" in host:
        url = f"{base}/src/{encoded_ref}/{encoded_path}"
        fragment = "lines-"
    else:
        url = f"{base}/blob/{encoded_ref}/{encoded_path}"
        fragment = "L"

    try:
        line = int(line_number) if line_number not in (None, "") else 0
    except (TypeError, ValueError):
        line = 0
    if line > 0:
        url = f"{url}#{fragment}{line}"
    return url


def report_source_url(report, file_path: object, line_number: object = None) -> Optional[str]:
    """Build a source URL from a ScanReport-like object's git metadata."""
    git_metadata = getattr(report, "git_metadata", None)
    if git_metadata is None:
        return None
    repository_url = getattr(git_metadata, "repository_url", None)
    commit_hash = getattr(git_metadata, "commit_hash", None)
    branch = getattr(git_metadata, "branch", None)
    commit_text = commit_hash.strip() if isinstance(commit_hash, str) else ""
    branch_text = branch.strip() if isinstance(branch, str) else ""
    ref = commit_text if commit_text and commit_text.lower() != "pending" else branch_text or "main"
    return source_file_url(repository_url, ref, file_path, line_number)
