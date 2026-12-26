"""
Detect-Secrets Scanner
======================

Secret detection using the detect-secrets Python library.
Scans files for high-entropy strings, private keys, credentials, and tokens.
"""

from __future__ import annotations

import asyncio
import importlib.metadata
import importlib.util
import logging
import os
import re
import stat
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, List, Optional

from ..base.config import ScanConfig
from ..base.models import Finding, ScanType, Severity
from .base_scanner import BaseScanner
from .secret_allowlist import is_allowlisted_secret

if TYPE_CHECKING:  # pragma: no cover
    from detect_secrets import SecretsCollection

logger = logging.getLogger(__name__)

_INLINE_ALLOWLIST_FILTER = "detect_secrets.filters.allowlist.is_line_allowlisted"
_MAX_FILE_BYTES = 5 * 1024 * 1024
_EXCLUDED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "site-packages",
    "vendor",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    "dist",
    "build",
    "coverage",
    "htmlcov",
    "test-results",
    "playwright-report",
    "storybook-static",
    ".vite",
    ".tox",
    ".nox",
    ".cache",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".next",
    ".nuxt",
    "target",
    ".playwright-mcp",
    ".superpowers",
    "uploads",
    "scan-results",
    "security-reports",
    "temp",
}
_EXCLUDED_FILES = {".coverage", ".ds_store"}
_SAMPLE_FILE_RE = re.compile(
    r"^(?:\.env\.(?:example|sample|template|dist)|.+\.(?:example|sample|template|dist))$",
    re.IGNORECASE,
)


class DetectSecretsScanner(BaseScanner):
    """
    Detect-secrets secret detection scanner.

    Uses the detect-secrets library to find:
    - High-entropy strings (passwords, tokens)
    - Private keys
    - AWS/GCP/Azure credentials
    - OAuth tokens
    - Database connection strings
    """

    SCANNER_NAME = "detect-secrets"
    SCANNER_TYPE = ScanType.SECRETS

    def __init__(self, config: ScanConfig = None):
        super().__init__(config)

    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        self.log_scan_start(target, scan_id)
        start_time = asyncio.get_event_loop().time()
        findings = []

        try:
            scan_path = Path(target)
            if not scan_path.exists():
                logger.warning("Target path does not exist: %s", target)
                return findings

            secrets_collection = await asyncio.to_thread(
                self._scan_directory,
                scan_path,
                bool(kwargs.get("disable_inline_allowlist", False)),
            )

            findings = self._secrets_to_findings(
                secrets_collection, scan_id, root=scan_path
            )

        except Exception as e:
            self.log_scan_error(scan_id, e)
            raise

        duration = asyncio.get_event_loop().time() - start_time
        self.log_scan_complete(scan_id, len(findings), duration)
        return findings

    async def is_available(self) -> bool:
        try:
            return importlib.util.find_spec("detect_secrets") is not None
        except (ImportError, ValueError):
            return False

    async def get_version(self) -> str:
        try:
            return importlib.metadata.version("detect-secrets")
        except importlib.metadata.PackageNotFoundError:
            # Intentional fallback for this recoverable condition.
            pass
        except Exception:
            # Best-effort operation; a recoverable failure must not mask the primary result.
            _ = None
        try:
            import detect_secrets
            version = getattr(detect_secrets, "__version__", None)
            return str(version) if version else "unknown"
        except ImportError:
            return "unknown"

    def _scan_directory(
        self,
        scan_path: Path,
        disable_inline_allowlist: bool = False,
    ) -> SecretsCollection:
        try:
            from detect_secrets import SecretsCollection
            from detect_secrets.settings import (
                default_settings,
                get_settings,
                transient_settings,
            )
        except ImportError as exc:  # pragma: no cover - depends on environment
            raise RuntimeError("detect-secrets is not installed") from exc

        secrets = SecretsCollection()
        if disable_inline_allowlist:
            with default_settings():
                config = get_settings().json()
            config["filters_used"] = [
                item
                for item in config.get("filters_used", [])
                if item.get("path") != _INLINE_ALLOWLIST_FILTER
            ]
            settings_context = transient_settings(config)
        else:
            settings_context = default_settings()

        with settings_context:
            for root, dirs, files in os.walk(scan_path, followlinks=False):
                dirs[:] = [
                    name
                    for name in dirs
                    if not self._is_excluded(Path(root) / name, root=scan_path)
                ]
                for name in files:
                    file_path = Path(root) / name
                    if not self._is_scannable_file(file_path, root=scan_path):
                        continue
                    try:
                        secrets.scan_file(str(file_path))
                    except Exception as e:
                        logger.debug("Skipping %s: %s", file_path, e)
        return secrets

    def _is_scannable_file(
        self, file_path: Path, root: Optional[Path] = None
    ) -> bool:
        # Symlinks, FIFOs, sockets, and devices are attacker-controlled paths
        # that could block or exhaust a scanner thread.
        if file_path.is_symlink():
            return False
        try:
            file_stat = file_path.stat(follow_symlinks=False)
        except OSError:
            return False
        if not stat.S_ISREG(file_stat.st_mode):
            return False
        if file_stat.st_size > _MAX_FILE_BYTES:
            logger.debug("Skipping oversized file: %s", file_path)
            return False
        if _SAMPLE_FILE_RE.match(file_path.name):
            return False
        return not self._is_excluded(file_path, root=root)

    def _is_excluded(
        self, file_path: Path, root: Optional[Path] = None
    ) -> bool:
        candidate = file_path
        if root is not None:
            try:
                candidate = file_path.relative_to(root)
            except ValueError:
                candidate = file_path
        parts = [part.lower() for part in candidate.parts]
        if any(
            part in _EXCLUDED_DIRS or part.endswith(".egg-info")
            for part in parts[:-1]
        ):
            return True
        if any(part in _EXCLUDED_DIRS for part in parts):
            # Directories are passed here while pruning the walk.
            return True
        name = candidate.name.lower()
        if name in _EXCLUDED_FILES:
            return True
        return False

    def _secrets_to_findings(
        self,
        secrets: SecretsCollection,
        scan_id: str,
        root: Optional[Path] = None,
    ) -> List[Finding]:
        findings = []
        index = 0
        resolved_root: Optional[Path] = None
        if root is not None:
            try:
                resolved_root = Path(root).resolve()
            except OSError:
                resolved_root = Path(root)

        for filename in secrets.files:
            display_name = str(filename)
            if resolved_root is not None:
                try:
                    display_name = (
                        Path(filename)
                        .resolve()
                        .relative_to(resolved_root)
                        .as_posix()
                    )
                except (ValueError, OSError):
                    display_name = str(filename)
            for secret in secrets[filename]:
                finding = self._secret_to_finding(
                    secret, display_name, scan_id, index
                )
                if finding:
                    findings.append(finding)
                    index += 1

        return findings

    def _secret_field(self, secret: Any, key: str, default: Any = None) -> Any:
        if isinstance(secret, Mapping):
            if key == "secret":
                return secret.get("secret", secret.get("secret_value", default))
            return secret.get(key, default)
        attributes = {
            "hashed_secret": ("secret_hash", "hashed_secret"),
            "type": ("type",),
            "line_number": ("line_number",),
            "is_verified": ("is_verified",),
            "description": ("description",),
            "secret": ("secret_value",),
        }.get(key, (key,))
        for attribute in attributes:
            if hasattr(secret, attribute):
                return getattr(secret, attribute)
        return default

    def _secret_to_finding(
        self,
        secret: Any,
        filename: str,
        scan_id: str,
        index: int
    ) -> Optional[Finding]:
        try:
            secret_type = self._secret_field(secret, "type", "Unknown")
            is_verified = self._secret_field(secret, "is_verified", False)
            line_number = self._secret_field(secret, "line_number", 0)
            raw_secret = self._secret_field(secret, "secret", "")
            if is_allowlisted_secret(
                "detect-secrets",
                f"DS-{secret_type}",
                filename,
                str(raw_secret or ""),
            ):
                return None

            severity = Severity.CRITICAL if is_verified else Severity.HIGH

            return Finding(
                id=f"detect-secrets-{scan_id}-{index}",
                source="detect-secrets",
                rule_id=f"DS-{secret_type}",
                title=f"Secret Detected: {secret_type}",
                description=self._secret_field(secret, "description", ""),
                severity=severity,
                confidence="High" if is_verified else "Medium",
                location={
                    "file": filename,
                    "line": line_number,
                },
                recommendation=(
                    "Immediately rotate this secret. Check if it was "
                    "committed to the repository and clean the git history."
                ),
                scan_type=ScanType.SECRETS,
                raw_output={
                    "type": secret_type,
                    "filename": filename,
                    "line_number": line_number,
                    "is_verified": bool(is_verified),
                    "hashed_secret": self._secret_field(secret, "hashed_secret", ""),
                }
            )
        except Exception as e:
            logger.error("Failed to create finding for secret: %s", e)
            return None
