"""
Git repository cloning utilities
"""
import asyncio
import base64
import ipaddress
import logging
import re
import shutil
import socket
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from git import GitCommandError, InvalidGitRepositoryError, Repo

from config import settings
from utils.datetime_utils import utc_now
from utils.scrub import scrub_text
from utils.url_redaction import strip_url_credentials

logger = logging.getLogger(__name__)

# Schemes we are willing to clone over (file:// and plain local paths are rejected)
ALLOWED_GIT_SCHEMES = ("https", "http", "ssh", "git")


class RepoCloneError(Exception):
    """Custom exception for repository cloning errors"""
    pass


def _reject_non_canonical_numeric_host(host: str) -> None:
    """Reject octal, hex, integer, and short-form IPv4 host spellings.

    ``inet_aton`` accepts forms such as ``2130706433``, ``0x7f000001``,
    ``0177.0.0.1``, and ``127.1`` while ``ipaddress`` does not. Git and libcurl
    still resolve those forms to 127.0.0.1, which bypasses a host check that
    only understands canonical literals.
    """
    try:
        ipaddress.ip_address(host)
        return
    except ValueError:
        # Malformed or unavailable input; ignore this recoverable error and continue.
        pass
    try:
        socket.inet_aton(host)
    except OSError:
        return
    raise RepoCloneError(
        "Repository host must use canonical IPv4 or IPv6 notation"
    )


def _is_private_host(host: str) -> bool:
    """Return True if host resolves to a loopback/private/link-local/reserved address."""
    try:
        ip = ipaddress.ip_address(host)
        candidates = [ip]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror:
            # Unresolvable hostnames are allowed; git will fail later if truly invalid.
            return False
        candidates = [info[4][0] for info in infos if info and len(info) > 4 and info[4]]

    for candidate in candidates:
        try:
            ip = ipaddress.ip_address(candidate)
        except ValueError:
            continue
        if (
            ip.is_loopback
            or ip.is_private
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return True
    return False


def validate_repo_url(repo_url: str) -> None:
    """
    Validate a repository URL before cloning to prevent SSRF and local-file access.

    Raises RepoCloneError for disallowed schemes, local paths, and private hosts.
    """
    url = (repo_url or "").strip()
    if not url:
        raise RepoCloneError("Repository URL is required")

    try:
        parsed = urlparse(url)
    except ValueError:
        raise RepoCloneError("Invalid repository URL") from None
    if parsed.scheme:
        scheme = parsed.scheme.lower()
        if scheme not in ALLOWED_GIT_SCHEMES:
            raise RepoCloneError(f"Unsupported repository URL scheme: {parsed.scheme}")
        if scheme in ("http", "https", "git") and (
            parsed.username is not None or parsed.password is not None
        ):
            raise RepoCloneError(
                "Repository URL must not embed credentials - use a project access token"
            )
        if scheme == "ssh" and parsed.password is not None:
            raise RepoCloneError(
                "Repository URL must not embed credentials - use a project access token"
            )
        if scheme == "ssh":
            userinfo = parsed.netloc.rsplit("@", 1)[0] if "@" in parsed.netloc else ""
            if parsed.netloc.count("@") > 1 or "%40" in userinfo.lower():
                raise RepoCloneError(
                    "Repository URL must not embed credentials - use a project access token"
                )
        host = parsed.hostname
        if not host:
            raise RepoCloneError("Repository URL has no host")
        _validate_host_value(host)
        if parsed.username and parsed.username.startswith("-"):
            raise RepoCloneError("Repository URL has an invalid username")
        if _is_private_host(host):
            raise RepoCloneError(f"Repository host is not allowed: {host}")
    else:
        # scp-like syntax: git@github.com:owner/repo.git OR a local path
        at_parts = url.split("@")
        if len(at_parts) > 2:
            raise RepoCloneError(
                "Repository URL must not embed credentials - use a project access token"
            )
        if len(at_parts) == 2 and at_parts[0].startswith("-"):
            raise RepoCloneError("Repository URL has an invalid username")
        user_host = at_parts[-1]
        if ":" in user_host and not user_host.startswith(":"):
            if user_host.startswith("[") and "]:" in user_host:
                host = user_host[1 : user_host.index("]:")]
            else:
                host = user_host.split(":", 1)[0]
            _validate_host_value(host)
            if _is_private_host(host):
                raise RepoCloneError(f"Repository host is not allowed: {host}")
        else:
            raise RepoCloneError("Repository URL must be a remote git URL (no local paths)")


def _validate_host_value(host: str) -> None:
    """Reject option-like and control-character host values."""
    if not host or host.startswith("-"):
        raise RepoCloneError("Repository URL has an invalid host")
    if any(char.isspace() or ord(char) < 32 for char in host):
        raise RepoCloneError("Repository URL has an invalid host")
    _reject_non_canonical_numeric_host(host)


_FETCH_REF_RE = re.compile(r"^[A-Za-z0-9._/-]{1,255}$")


def validate_fetch_ref(fetch_ref: str) -> str:
    """Validate a server-constructed ref passed to ``git fetch``.

    The value is never taken directly from a webhook. Reject option-like
    values, traversal, empty components, and characters that could change
    Git's argument parsing.
    """
    value = fetch_ref or ""
    if (
        not _FETCH_REF_RE.fullmatch(value)
        or value.startswith("-")
        or ".." in value
        or value.startswith("/")
        or value.endswith("/")
        or "//" in value
    ):
        raise RepoCloneError("Invalid git fetch ref")
    return value


class GitRepoCloner:
    """Handles git repository cloning operations"""
    
    def __init__(self, base_temp_dir: Optional[str] = None):
        self.base_temp_dir = Path(base_temp_dir or settings.temp_dir)
        self.base_temp_dir.mkdir(parents=True, exist_ok=True)
    
    def _get_repo_name(self, repo_url: str) -> str:
        """Extract repository name from URL"""
        raw = repo_url.split("?", 1)[0].split("#", 1)[0].rstrip("/")
        if "://" in raw:
            path = urlparse(raw).path
        elif "@" in raw and ":" in raw.rsplit("@", 1)[-1]:
            path = raw.rsplit("@", 1)[-1].split(":", 1)[1]
        else:
            path = raw
        path = path.replace("\\", "/")
        name = path.rsplit("/", 1)[-1]
        if name.endswith(".git"):
            name = name[:-4]
        return name

    def _sanitize_path(self, path: str) -> str:
        """Sanitize path for filesystem safety"""
        path = path.replace("\\", "_").replace("/", "_")
        path = re.sub(r"[^A-Za-z0-9._-]", "_", path)
        path = re.sub(r"\.{2,}", "_", path).strip(". ")
        return path or "repo"
    
    @staticmethod
    def _clone_environment(
        repo_url: str,
        token: Optional[str],
        follow_redirects: bool,
    ) -> Dict[str, str]:
        """Build git config for the clone without exposing credentials in argv.

        The token is passed as a URL-scoped ``http.extraHeader`` through git's
        environment-based config. It therefore never appears in the clone URL,
        the process command line, or GitPython error messages. Tokens require
        HTTPS, and redirects are disabled for gate clones.
        """
        env: Dict[str, str] = {"GIT_TERMINAL_PROMPT": "0"}
        entries: list[tuple[str, str]] = []
        if not follow_redirects:
            entries.append(("http.followRedirects", "false"))
        if token:
            if any(char in token for char in "\r\n\0"):
                raise RepoCloneError("Repository access token is invalid")
            parsed = urlparse(repo_url)
            scheme = parsed.scheme.lower()
            if scheme in ("http", "git"):
                raise RepoCloneError(
                    "Repository access tokens require an HTTPS clone URL"
                )
            # SSH and scp-style URLs authenticate with keys, not the project
            # token, so leave those clones unchanged.
            if scheme == "https":
                host = parsed.hostname
                if not host:
                    raise RepoCloneError("Repository URL has no host")
                try:
                    port = parsed.port
                except ValueError:
                    raise RepoCloneError(
                        "Repository URL has an invalid port"
                    ) from None
                netloc = f"[{host}]" if ":" in host else host
                if port:
                    netloc = f"{netloc}:{port}"
                encoded_token = base64.b64encode(
                    f"{token}:".encode("utf-8")
                ).decode("ascii")
                entries.append(
                    (
                        f"http.https://{netloc}/.extraHeader",
                        f"Authorization: Basic {encoded_token}",
                    )
                )
                entries.append(("credential.helper", ""))
        env["GIT_CONFIG_COUNT"] = str(len(entries))
        for index, (key, value) in enumerate(entries):
            env[f"GIT_CONFIG_KEY_{index}"] = key
            env[f"GIT_CONFIG_VALUE_{index}"] = value
        return env

    async def clone_repository(
        self,
        repo_url: str,
        branch: Optional[str] = None,
        commit_hash: Optional[str] = None,
        depth: int = 1,
        token: Optional[str] = None,
        follow_redirects: bool = True,
        fetch_ref: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Clone a git repository with specified branch/commit

        Args:
            repo_url: Repository URL to clone
            branch: Specific branch to clone (optional)
            commit_hash: Specific commit to checkout (optional)
            depth: Clone depth (default: 1 for shallow clone)
            token: Optional access token for HTTPS clones
            follow_redirects: Follow HTTP redirects (disable for untrusted URLs)
            fetch_ref: Server-built ref to fetch and check out (optional)

        Returns:
            Dict containing clone information and local path
        """
        if fetch_ref is not None:
            fetch_ref = validate_fetch_ref(fetch_ref)
            if commit_hash:
                raise RepoCloneError(
                    "fetch_ref and commit_hash cannot be used together"
                )
        validate_repo_url(repo_url)
        clone_env = self._clone_environment(repo_url, token, follow_redirects)

        repo_name = self._get_repo_name(repo_url)
        sanitized_name = self._sanitize_path(repo_name)
        
        # Create unique directory with timestamp
        timestamp = utc_now().strftime("%Y%m%d_%H%M%S_%f")
        clone_dir = self.base_temp_dir / f"{sanitized_name}_{timestamp}"
        try:
            clone_dir.resolve().relative_to(self.base_temp_dir.resolve())
        except ValueError:
            raise RepoCloneError("Invalid repository name") from None
        
        try:
            logger.info(f"Cloning repository {scrub_text(repo_url, limit=500)} to {clone_dir}")
            
            # Prepare clone options
            clone_kwargs = {
                'depth': depth if not commit_hash else None,  # Can't use depth with specific commit
                'single_branch': True if branch and not commit_hash else False,
                'branch': branch if branch and not commit_hash else None
            }
            
            # Remove None values
            clone_kwargs = {k: v for k, v in clone_kwargs.items() if v is not None}
            
            # Clone the repository (bounded by configured timeout)
            try:
                repo = await asyncio.wait_for(
                    asyncio.get_event_loop().run_in_executor(
                        None,
                        lambda: Repo.clone_from(
                            repo_url,
                            clone_dir,
                            env=clone_env,
                            **clone_kwargs,
                        )
                    ),
                    timeout=settings.git_clone_timeout,
                )
            except asyncio.TimeoutError:
                self._cleanup_directory(clone_dir)
                raise RepoCloneError(
                    f"Repository clone timed out after {settings.git_clone_timeout} seconds"
                ) from None
            
            # Check out an explicit commit, or fetch a server-selected ref.
            if fetch_ref:
                logger.info("Fetching ref %s", fetch_ref)
                try:
                    await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda: repo.git.fetch(
                                "--depth=1",
                                "--no-tags",
                                "origin",
                                fetch_ref,
                                env=clone_env,
                            ),
                        ),
                        timeout=settings.git_clone_timeout,
                    )
                    await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda: repo.git.checkout("FETCH_HEAD"),
                        ),
                        timeout=settings.git_clone_timeout,
                    )
                except asyncio.TimeoutError:
                    self._cleanup_directory(clone_dir)
                    raise RepoCloneError(
                        f"Ref fetch timed out after {settings.git_clone_timeout} seconds"
                    ) from None
            elif commit_hash:
                logger.info(f"Checking out commit {commit_hash}")
                try:
                    await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(
                            None,
                            lambda: repo.git.checkout(commit_hash)
                        ),
                        timeout=settings.git_clone_timeout,
                    )
                except asyncio.TimeoutError:
                    self._cleanup_directory(clone_dir)
                    raise RepoCloneError(
                        f"Commit checkout timed out after {settings.git_clone_timeout} seconds"
                    ) from None
            
            # Get repository metadata
            head_commit = repo.head.commit
            metadata = {
                'repository_url': strip_url_credentials(repo_url),
                'local_path': str(clone_dir),
                'branch': branch or (None if repo.head.is_detached else repo.active_branch.name),
                'commit_hash': head_commit.hexsha,
                'commit_message': head_commit.message.strip(),
                'commit_author': str(head_commit.author),
                'commit_timestamp': datetime.fromtimestamp(
                    head_commit.committed_date, 
                    tz=timezone.utc
                ),
                'clone_timestamp': datetime.now(timezone.utc),
                'is_shallow': repo.git.rev_parse('--is-shallow-repository') == 'true'
            }
            
            logger.info(f"Successfully cloned repository to {clone_dir}")
            return metadata
            
        except GitCommandError as e:
            error_msg = f"Git command failed: {scrub_text(e, limit=500)}"
            logger.error(error_msg)
            self._cleanup_directory(clone_dir)
            raise RepoCloneError(error_msg) from e
            
        except InvalidGitRepositoryError as e:
            error_msg = f"Invalid git repository: {scrub_text(e, limit=500)}"
            logger.error(error_msg)
            self._cleanup_directory(clone_dir)
            raise RepoCloneError(error_msg) from e
            
        except Exception as e:
            error_msg = f"Unexpected error during clone: {scrub_text(e, limit=500)}"
            logger.error(error_msg)
            self._cleanup_directory(clone_dir)
            raise RepoCloneError(error_msg) from e
    
    def _cleanup_directory(self, directory: Path) -> None:
        """Safely remove directory and contents"""
        try:
            if directory.exists():
                shutil.rmtree(directory, ignore_errors=True)
                logger.info(f"Cleaned up directory: {directory}")
        except Exception as e:
            logger.warning(f"Failed to cleanup directory {directory}: {e}")
    
    async def cleanup_repository(self, local_path: str) -> bool:
        """
        Clean up cloned repository
        
        Args:
            local_path: Path to the cloned repository
            
        Returns:
            True if cleanup successful, False otherwise
        """
        try:
            path = Path(local_path)
            if path.exists():
                await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: shutil.rmtree(path, ignore_errors=True)
                )
                logger.info(f"Successfully cleaned up repository at {local_path}")
                return True
            else:
                logger.warning(f"Repository path does not exist: {local_path}")
                return True  # Consider it cleaned up
                
        except Exception as e:
            logger.error(f"Failed to cleanup repository at {local_path}: {e}")
            return False
    
    async def get_repository_info(self, local_path: str) -> Dict[str, Any]:
        """
        Get detailed information about a cloned repository
        
        Args:
            local_path: Path to the cloned repository
            
        Returns:
            Dictionary with repository information
        """
        try:
            repo = Repo(local_path)
            head_commit = repo.head.commit
            
            # Get repository statistics
            total_commits = sum(1 for _ in repo.iter_commits())
            
            # Get file statistics
            repo_path = Path(local_path)
            all_files = list(repo_path.rglob('*'))
            code_files = [
                f for f in all_files 
                if f.is_file() and f.suffix in [
                    '.py', '.js', '.ts', '.java', '.c', '.cpp', '.cs', '.go', 
                    '.rb', '.php', '.swift', '.kt', '.rs', '.scala', '.sh'
                ]
            ]
            
            return {
                'total_commits': total_commits,
                'total_files': len([f for f in all_files if f.is_file()]),
                'code_files': len(code_files),
                'languages': list(set(f.suffix[1:] for f in code_files if f.suffix)),
                'size_bytes': sum(f.stat().st_size for f in all_files if f.is_file()),
                'last_commit': {
                    'hash': head_commit.hexsha,
                    'message': head_commit.message.strip(),
                    'author': str(head_commit.author),
                    'timestamp': datetime.fromtimestamp(
                        head_commit.committed_date, 
                        tz=timezone.utc
                    )
                },
                'branches': [ref.name for ref in repo.refs if 'remotes' not in ref.name],
                'tags': [tag.name for tag in repo.tags]
            }
            
        except Exception as e:
            logger.error(f"Failed to get repository info for {local_path}: {e}")
            return {}
    
    async def validate_repository(self, local_path: str) -> bool:
        """
        Validate that a cloned repository is accessible and valid
        
        Args:
            local_path: Path to the cloned repository
            
        Returns:
            True if repository is valid, False otherwise
        """
        try:
            path = Path(local_path)
            if not path.exists():
                logger.error(f"Repository path does not exist: {local_path}")
                return False
            
            repo = Repo(local_path)
            # Try to access basic repo information
            _ = repo.head.commit
            
            logger.info(f"Repository validation successful: {local_path}")
            return True
            
        except Exception as e:
            logger.error(f"Repository validation failed for {local_path}: {e}")
            return False


# Convenience function for simple cloning
async def clone_repo_simple(
    repo_url: str,
    branch: Optional[str] = None,
    commit_hash: Optional[str] = None
) -> Dict[str, Any]:
    """
    Simple wrapper for repository cloning
    
    Args:
        repo_url: Repository URL to clone
        branch: Specific branch to clone (optional)
        commit_hash: Specific commit to checkout (optional)
        
    Returns:
        Dict containing clone information and local path
    """
    cloner = GitRepoCloner()
    return await cloner.clone_repository(repo_url, branch, commit_hash)


# Global cloner instance
repo_cloner = GitRepoCloner()
