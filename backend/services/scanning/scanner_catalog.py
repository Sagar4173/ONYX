"""Canonical scanner inventory and health detection.

The public health endpoints report against the same 14-scanner inventory as
the CLI full profile. This module keeps the catalog in one place so /health
and /api/scanners/health cannot drift apart again.
"""
from __future__ import annotations

import asyncio
import importlib.metadata
import importlib.util
import json
import logging
import re
import shutil
from typing import Any, Dict, Optional

from onyx_cli.tool_paths import resolve_tool

logger = logging.getLogger(__name__)

CANONICAL_SCANNERS: tuple[str, ...] = (
    "ai-app",
    "bandit",
    "checkov",
    "codeql",
    "dependency-governance",
    "detect-secrets",
    "gitleaks",
    "lynis",
    "nuclei",
    "safety",
    "semgrep",
    "sops",
    "trivy",
    "zap",
)

COMMAND_TIMEOUT_SECONDS = 5.0
_UNKNOWN_VERSION = "unknown"
_NOT_INSTALLED_VERSION = "N/A"

_BUILTIN_VERSIONS = {
    "ai-app": "1.0.0",
    "dependency-governance": "1.0.0",
}

_BINARY_SPECS: Dict[str, Dict[str, Any]] = {
    "bandit": {
        "path_attr": "bandit_path",
        "tool": "bandit",
        "args": ("--version",),
    },
    "checkov": {
        "path_attr": None,
        "tool": "checkov",
        "args": ("--version",),
        # Cold Checkov imports can exceed 15s while all scanner version
        # checks compete for the container's CPU during startup.
        "timeout": 30.0,
    },
    "codeql": {
        "path_attr": "codeql_path",
        "tool": "codeql",
        "args": ("version",),
    },
    "gitleaks": {
        "path_attr": "gitleaks_path",
        "tool": "gitleaks",
        "args": ("version",),
    },
    "lynis": {
        "path_attr": "lynis_path",
        "tool": "lynis",
        "args": ("--version",),
    },
    "nuclei": {
        "path_attr": "nuclei_path",
        "tool": "nuclei",
        "args": ("-version",),
    },
    "safety": {
        "path_attr": "safety_path",
        "tool": "safety",
        "args": ("--version",),
        # Cold Safety imports can exceed the 5s default while all scanner
        # version checks compete for two container CPUs.
        "timeout": 30.0,
    },
    "semgrep": {
        "path_attr": "semgrep_path",
        "tool": "semgrep",
        "args": ("--version",),
        "timeout": 30.0,
    },
    "sops": {
        "path_attr": None,
        "tool": "sops",
        "args": ("--version",),
    },
    "trivy": {
        "path_attr": "trivy_path",
        "tool": "trivy",
        "args": ("version", "--format", "json"),
    },
    "zap": {
        "path_attr": None,
        "tool": "zap",
        "args": ("-version",),
        "timeout": 30.0,
    },
}

_ZAP_BINARY_NAMES = ("zap.sh", "zap", "zap.bat", "zap.exe")
_VERSION_RE = re.compile(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?")


def _result(
    *,
    status: str,
    state: str,
    enabled: bool,
    installed: bool,
    builtin: bool,
    version: str = _NOT_INSTALLED_VERSION,
    reason: Optional[str] = None,
    error: Optional[str] = None,
) -> Dict[str, Any]:
    item: Dict[str, Any] = {
        "status": status,
        "state": state,
        "enabled": bool(enabled),
        "installed": bool(installed),
        "builtin": bool(builtin),
        "version": version,
        "reason": reason,
    }
    if error is not None:
        item["error"] = error
    return item


def _setting_flag_name(name: str) -> str:
    return f"enable_{name.replace('-', '_')}"


def _safe_enabled(name: str, settings_obj: Any) -> bool:
    try:
        return bool(getattr(settings_obj, _setting_flag_name(name), True))
    except Exception:
        return True


def _locate_executable(name: str, settings_obj: Any) -> Optional[str]:
    """Return an installed executable path without trusting the scan cwd."""
    if name == "zap":
        for candidate in _ZAP_BINARY_NAMES:
            found = shutil.which(candidate) or resolve_tool(candidate)
            if found:
                return found
        return None

    spec = _BINARY_SPECS[name]
    tool = spec["tool"]
    path_attr = spec["path_attr"]
    configured = getattr(settings_obj, path_attr, None) if path_attr else None

    if configured:
        found = shutil.which(configured)
        if found:
            return found
        if configured != tool:
            return None
        return resolve_tool(tool)

    return resolve_tool(tool) or shutil.which(tool)


def _module_available(module_name: str) -> bool:
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ValueError, AttributeError):
        return False


def _module_version(distribution_name: str) -> str:
    try:
        return importlib.metadata.version(distribution_name)
    except Exception:
        return _UNKNOWN_VERSION


def _parse_version(
    scanner_name: str,
    stdout: bytes,
    stderr: bytes = b"",
) -> str:
    stdout_text = stdout.decode(errors="replace").strip()
    stderr_text = stderr.decode(errors="replace").strip()
    if scanner_name == "trivy" and stdout_text:
        try:
            payload = json.loads(stdout_text)
            version = payload.get("Version") if isinstance(payload, dict) else None
            if version:
                return str(version)[:50]
        except (ValueError, TypeError):
            # Intentional fallback for this recoverable condition.
            pass
    if scanner_name == "zap":
        # zap.sh prints the Java runtime version and memory tuning lines before
        # the actual ZAP release on its final line.
        for text in (reversed(stdout_text.splitlines()), reversed(stderr_text.splitlines())):
            for line in text:
                match = _VERSION_RE.search(line)
                if match:
                    return match.group(0)[:50]
    for text in (stdout_text, stderr_text):
        match = _VERSION_RE.search(text)
        if match:
            return match.group(0)[:50]
    for text in (stdout_text, stderr_text):
        if text:
            return text.splitlines()[0][:50]
    return _UNKNOWN_VERSION


async def check_command_availability(
    scanner_name: str,
    command: list[str],
    *,
    timeout: float = COMMAND_TIMEOUT_SECONDS,
) -> Dict[str, Any]:
    """Run a scanner's version command and return a redacted status dict."""
    process = None
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(
            process.communicate(), timeout=timeout
        )
        if process.returncode == 0:
            return {
                "status": "available",
                "version": _parse_version(scanner_name, stdout, stderr),
            }
        return {"status": "unavailable", "version": "N/A", "error": "Command failed"}
    except asyncio.TimeoutError:
        if process is not None:
            try:
                process.kill()
                await process.wait()
            except Exception:
                # Best-effort operation; a recoverable failure must not mask the primary result.
                _ = None
        return {"status": "unavailable", "version": "N/A", "error": "Timeout"}
    except FileNotFoundError:
        return {
            "status": "not_installed",
            "version": "N/A",
            "error": "Scanner not found in PATH",
        }
    except Exception as exc:
        logger.warning(
            "Scanner availability check failed for %s (%s)",
            scanner_name,
            type(exc).__name__,
        )
        return {"status": "error", "version": "N/A", "error": "Check failed"}


async def _detect_scanner(
    name: str,
    *,
    settings_obj: Any,
    check_versions: bool,
) -> Dict[str, Any]:
    enabled = _safe_enabled(name, settings_obj)
    builtin = name in _BUILTIN_VERSIONS

    if builtin:
        version = _BUILTIN_VERSIONS[name]
        if not enabled:
            return _result(
                status="disabled",
                state="disabled",
                enabled=False,
                installed=True,
                builtin=True,
                version=version,
                reason="disabled by configuration",
            )
        return _result(
            status="available",
            state="active",
            enabled=True,
            installed=True,
            builtin=True,
            version=version,
        )

    if name == "detect-secrets":
        installed = _module_available("detect_secrets")
        if not enabled:
            return _result(
                status="disabled",
                state="disabled",
                enabled=False,
                installed=installed,
                builtin=False,
                reason="disabled by configuration",
            )
        if not installed:
            return _result(
                status="not_installed",
                state="missing",
                enabled=True,
                installed=False,
                builtin=False,
                reason="Python module not installed",
                error="Python module not installed",
            )
        return _result(
            status="available",
            state="active",
            enabled=True,
            installed=True,
            builtin=False,
            version=_module_version("detect-secrets"),
        )

    executable = _locate_executable(name, settings_obj)
    installed = executable is not None
    if not enabled:
        return _result(
            status="disabled",
            state="disabled",
            enabled=False,
            installed=installed,
            builtin=False,
            reason="disabled by configuration",
        )
    if not executable:
        return _result(
            status="not_installed",
            state="missing",
            enabled=True,
            installed=False,
            builtin=False,
            reason="executable not found in PATH",
            error="Scanner not found in PATH",
        )
    if not check_versions:
        return _result(
            status="available",
            state="active",
            enabled=True,
            installed=True,
            builtin=False,
        )

    spec = _BINARY_SPECS[name]
    check = await check_command_availability(
        name,
        [executable, *spec["args"]],
        timeout=spec.get("timeout", COMMAND_TIMEOUT_SECONDS),
    )
    status = check.get("status")
    if status == "available":
        return _result(
            status="available",
            state="active",
            enabled=True,
            installed=True,
            builtin=False,
            version=check.get("version") or _UNKNOWN_VERSION,
        )
    if status == "not_installed":
        return _result(
            status="not_installed",
            state="missing",
            enabled=True,
            installed=False,
            builtin=False,
            reason="executable not found in PATH",
            error="Scanner not found in PATH",
        )
    if status == "unavailable":
        error = check.get("error", "Command failed")
        reason = (
            "version check timed out"
            if error == "Timeout"
            else "version check failed"
        )
        return _result(
            status="unavailable",
            state="unavailable",
            enabled=True,
            installed=True,
            builtin=False,
            reason=reason,
            error=error,
        )
    return _result(
        status="error",
        state="error",
        enabled=True,
        installed=True,
        builtin=False,
        reason="health check failed",
        error="Check failed",
    )


async def _detect_scanner_safe(
    name: str,
    *,
    settings_obj: Any,
    check_versions: bool,
) -> Dict[str, Any]:
    try:
        return await _detect_scanner(
            name, settings_obj=settings_obj, check_versions=check_versions
        )
    except Exception as exc:
        logger.warning(
            "Scanner detection failed for %s (%s)", name, type(exc).__name__
        )
        return _result(
            status="error",
            state="error",
            enabled=_safe_enabled(name, settings_obj),
            installed=False,
            builtin=name in _BUILTIN_VERSIONS,
            reason="health check failed",
            error="Check failed",
        )


async def collect_scanner_health(
    *,
    settings_obj: Any = None,
    check_versions: bool = True,
) -> Dict[str, Dict[str, Any]]:
    """Return canonical scanner health keyed by canonical scanner name."""
    if settings_obj is None:
        from config import settings as settings_obj

    results = await asyncio.gather(
        *[
            _detect_scanner_safe(
                name,
                settings_obj=settings_obj,
                check_versions=check_versions,
            )
            for name in CANONICAL_SCANNERS
        ]
    )
    return dict(zip(CANONICAL_SCANNERS, results))


def summarize_scanner_health(
    results: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Summarize canonical scanner health, excluding disabled scanners."""
    total_count = len(CANONICAL_SCANNERS)
    enabled_count = sum(
        1 for name in CANONICAL_SCANNERS if results.get(name, {}).get("enabled")
    )
    available_count = sum(
        1
        for name in CANONICAL_SCANNERS
        if results.get(name, {}).get("status") == "available"
    )
    disabled_count = total_count - enabled_count

    if enabled_count == 0 or available_count == 0:
        overall_status = "unavailable"
    elif available_count == enabled_count:
        overall_status = "healthy"
    elif available_count >= max(1, enabled_count // 2):
        overall_status = "degraded"
    else:
        overall_status = "limited"

    return {
        "total_count": total_count,
        "enabled_count": enabled_count,
        "disabled_count": disabled_count,
        "available_count": available_count,
        "overall_status": overall_status,
    }


def available_scanner_names(results: Dict[str, Dict[str, Any]]) -> list[str]:
    return [
        name
        for name in CANONICAL_SCANNERS
        if results.get(name, {}).get("status") == "available"
    ]


def error_scanner_health(
    settings_obj: Any = None, *, reason: str = "health check failed"
) -> Dict[str, Dict[str, Any]]:
    """Build a redacted error map when scanner detection itself fails."""
    if settings_obj is None:
        from config import settings as settings_obj

    results = {}
    for name in CANONICAL_SCANNERS:
        builtin = name in _BUILTIN_VERSIONS
        results[name] = _result(
            status="error",
            state="error",
            enabled=_safe_enabled(name, settings_obj),
            installed=builtin,
            builtin=builtin,
            reason=reason,
            error="Check failed",
        )
    return results
