"""Local repository scans using the fixed gate scanner profile.

Imported lazily by :mod:`cli.onyx` so the CI ``gate`` client keeps working in
runners that do not install backend dependencies.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set
from urllib.parse import urlparse

from onyx_cli.finding_keys import finding_key, finding_line
from onyx_cli.gate_scanner import (
    GATE_EXCLUDE_PATTERNS,
    GateScanOptions,
    build_gate_scanners,
    discard_scan_mirror,
    run_gate_scan,
)
from onyx_cli.git_snapshot import SnapshotError, index_snapshot
from onyx_cli.scan_report import format_scan_result
from onyx_cli.scan_result import (
    EXIT_ERROR,
    SEVERITIES,
    LocalScanResult,
)
from onyx_cli.scanning.base.config import ScanConfig
from onyx_cli.scanning.base.models import Finding
from onyx_cli.scrub import scrub_text
from onyx_cli.terminal import safe_text, supports_color, terminal_width
from onyx_cli.tool_manager import (
    SCANNER_TO_TOOL,
    TOOL_DEPENDENCIES,
    configure_environment,
    ensure_tools_for_scanners,
    install_disabled,
)
from onyx_cli.tool_paths import path_tool, resolve_tool, unavailable_tool_path

DEFAULT_FAIL_ON = ("critical", "high")
PROFILES = ("gate", "full")
SCAN_MODES = ("repository", "live", "full_assessment")
CONFIG_FILE_NAMES = (".onyx.yaml", ".onyx.yml")
_CONFIG_KEYS = frozenset({"profile", "scanners", "fail_on"})
_CONFIG_MAX_BYTES = 100_000
SCAN_FORMATS = ("text", "json", "sarif")
_SCAN_MODE_ALIASES = {
    "repository": "repository",
    "repo": "repository",
    "live": "live",
    "live_application": "live",
    "full": "full_assessment",
    "full_assessment": "full_assessment",
    "assessment": "full_assessment",
}
GATE_SCANNERS = ("bandit", "detect-secrets", "gitleaks", "semgrep")
FULL_SCANNERS = (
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
DAST_SCANNERS = ("nuclei", "zap")
_SCANNER_ALIASES = {
    "ai": "ai-app",
    "ai-app": "ai-app",
    "ai_app": "ai-app",
    "bandit": "bandit",
    "checkov": "checkov",
    "codeql": "codeql",
    "dependency-governance": "dependency-governance",
    "dependency_governance": "dependency-governance",
    "detect-secrets": "detect-secrets",
    "detect_secrets": "detect-secrets",
    "gitleaks": "gitleaks",
    "git-leaks": "gitleaks",
    "lynis": "lynis",
    "nuclei": "nuclei",
    "owasp-zap": "zap",
    "owasp_zap": "zap",
    "safety": "safety",
    "semgrep": "semgrep",
    "sops": "sops",
    "trivy": "trivy",
    "zap": "zap",
}
_SEVERITY_ORDER = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}


class LocalScanError(Exception):
    """An expected local-scan failure worth exit code 2."""


def parse_scanners(value: Optional[str]) -> Optional[List[str]]:
    """Parse a comma-separated scanner list without losing user formatting."""
    if value is None:
        return None
    items = [item.strip() for item in value.split(",")]
    scanners = [item for item in items if item]
    if not scanners:
        raise LocalScanError("Invalid --scanners value. Provide scanner names.")
    return scanners


def _normalize_scanner_name(name: str) -> Optional[str]:
    key = str(name).strip().lower()
    if not key:
        return None
    return _SCANNER_ALIASES.get(key, key)


def _normalize_scanners(values: Sequence[str]) -> List[str]:
    normalized: List[str] = []
    unknown: List[str] = []
    for value in values:
        name = _normalize_scanner_name(value)
        if name not in FULL_SCANNERS:
            unknown.append(str(value))
            continue
        if name not in normalized:
            normalized.append(name)
    if unknown:
        raise LocalScanError(
            f"Unknown scanner(s): {', '.join(unknown)}. "
            f"Available: {', '.join(FULL_SCANNERS)}"
        )
    return normalized


def _normalize_profile(profile: Optional[str]) -> str:
    value = (profile or "gate").strip().lower()
    if value == "default":
        return "gate"
    if value not in PROFILES:
        raise LocalScanError(
            f"Unknown profile: {profile}. Use one of: {', '.join(PROFILES)}"
        )
    return value


def _normalize_scan_mode(mode: Optional[str]) -> Optional[str]:
    if mode is None:
        return None
    value = str(mode).strip().lower()
    if not value:
        return None
    normalized = _SCAN_MODE_ALIASES.get(value)
    if normalized is None:
        raise LocalScanError(
            f"Unknown scan mode: {mode}. Use one of: {', '.join(SCAN_MODES)}"
        )
    return normalized


def _resolve_scan_mode(
    mode: Optional[str],
    *,
    target_url: Optional[str],
    host_audit: bool,
) -> str:
    normalized = _normalize_scan_mode(mode)
    if normalized is not None:
        return normalized
    if target_url or host_audit:
        return "full_assessment"
    return "repository"


def _validate_target_url(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or any(
            ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value
        )
    ):
        raise LocalScanError(
            "Invalid --target-url: provide an http:// or https:// URL without credentials, whitespace, or control characters."
        )
    parsed = urlparse(value)
    if (
        parsed.scheme.lower() not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise LocalScanError(
            "Invalid --target-url: provide an http:// or https:// URL without credentials or whitespace."
        )
    try:
        parsed.port
    except ValueError as exc:
        raise LocalScanError(
            "Invalid --target-url: port is not valid."
        ) from exc
    return value


def parse_fail_on(value: Optional[str]) -> List[str]:
    """Parse a comma-separated severity list; ``none`` disables failure."""
    if value is None:
        return list(DEFAULT_FAIL_ON)
    cleaned = value.strip().lower()
    if cleaned == "none":
        return []
    severities = [item.strip() for item in cleaned.split(",") if item.strip()]
    if not severities:
        raise LocalScanError(
            "Invalid --fail-on value. Use severities or 'none'."
        )
    invalid = [item for item in severities if item not in SEVERITIES]
    if invalid:
        raise LocalScanError(
            f"Invalid severity value(s): {', '.join(invalid)}. "
            f"Allowed: {', '.join(SEVERITIES)}"
        )
    return list(dict.fromkeys(severities))


def _severity_value(finding: Finding) -> str:
    severity = finding.severity
    value = getattr(severity, "value", severity)
    return str(value).strip().lower()


def _git(
    root: Path,
    *args: str,
    timeout: float = 60,
) -> subprocess.CompletedProcess[bytes]:
    git = path_tool("git")
    if git is None:
        raise LocalScanError("Git is required for --staged or --base. Install Git and run onyx doctor.")
    try:
        return subprocess.run(
            [git, "-C", str(root), *args],
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise LocalScanError("git executable not found") from exc
    except subprocess.TimeoutExpired as exc:
        raise LocalScanError("git command timed out") from exc


def repository_root(path: str | Path) -> Optional[Path]:
    """Return the Git work-tree root for ``path``, or None outside Git."""
    root = Path(path).resolve()
    if not root.exists():
        raise LocalScanError(f"Path does not exist: {root}")
    result = _git(root, "rev-parse", "--show-toplevel")
    if result.returncode != 0:
        return None
    value = result.stdout.decode("utf-8", errors="replace").strip()
    return Path(value).resolve() if value else None


def git_changed_files(
    root: str | Path,
    base: Optional[str] = None,
    staged: bool = False,
) -> Set[str]:
    """Return added/copied/modified/renamed paths from a Git diff."""
    if base and staged:
        raise LocalScanError("--base and --staged cannot be combined")
    if base and base.startswith("-"):
        raise LocalScanError("Invalid base revision")

    repo_root = repository_root(root)
    if repo_root is None:
        raise LocalScanError(
            f"Changed-file scanning requires a Git work tree: {root}"
        )

    args = ["diff", "--name-only", "--diff-filter=ACMR", "-z"]
    if staged:
        args.append("--cached")
    else:
        if not base:
            raise LocalScanError("Missing base revision")
        args.append(base)
    args.append("--")

    result = _git(repo_root, *args)
    if result.returncode != 0:
        detail = scrub_text(
            result.stderr.decode("utf-8", errors="replace"), limit=300
        )
        raise LocalScanError(f"git diff failed: {detail or 'unknown error'}")

    paths = result.stdout.decode("utf-8", errors="replace").split("\0")
    return {value for value in paths if value}


def _finding_payload(finding: Finding, root: Path) -> Dict[str, Any]:
    key = finding_key(finding, root)
    return {
        "rule_id": key.rule_id if key else (finding.rule_id or finding.title or "unknown"),
        "title": scrub_text(finding.title or "", limit=200),
        "description": scrub_text(finding.description or "", limit=1000),
        "severity": _severity_value(finding),
        "source": finding.source,
        "file": key.file if key else "",
        "line": finding_line(finding),
    }


def _sort_findings(findings: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(
        findings,
        key=lambda item: (
            _SEVERITY_ORDER.get(item.get("severity", ""), 99),
            item.get("file", ""),
            item.get("line", 0),
            item.get("rule_id", ""),
        ),
    )


def local_gate_options() -> GateScanOptions:
    """Resolve scanners from this environment without trusting the target PATH."""
    return GateScanOptions(
        bandit_path=resolve_tool("bandit") or unavailable_tool_path("bandit"),
        semgrep_path=resolve_tool("semgrep") or unavailable_tool_path("semgrep"),
        gitleaks_path=resolve_tool("gitleaks") or unavailable_tool_path("gitleaks"),
    )


def _tool_or_missing(name: str) -> str:
    return resolve_tool(name) or unavailable_tool_path(name)


def _zap_tool() -> str:
    for name in ("zap.sh", "zap", "zap.bat", "zap.exe"):
        resolved = resolve_tool(name)
        if resolved:
            return resolved
    return unavailable_tool_path("zap")


def _full_scan_config(
    options: GateScanOptions,
    *,
    target_url: Optional[str] = None,
    host_audit: bool = False,
) -> ScanConfig:
    return ScanConfig(
        scan_timeout=options.timeout_seconds,
        semgrep_timeout=options.timeout_seconds,
        sast_exclude_patterns=list(GATE_EXCLUDE_PATTERNS),
        bandit_path=options.bandit_path,
        semgrep_path=options.semgrep_path,
        gitleaks_path=options.gitleaks_path,
        trivy_path=_tool_or_missing("trivy"),
        checkov_path=_tool_or_missing("checkov"),
        codeql_path=_tool_or_missing("codeql"),
        nuclei_path=_tool_or_missing("nuclei"),
        safety_path=_tool_or_missing("safety"),
        sops_path=_tool_or_missing("sops"),
        lynis_path=_tool_or_missing("lynis"),
        zap_path=_zap_tool(),
        dast_target_allowlist=[target_url] if target_url else [],
        lynis_host_audit=bool(host_audit),
    )


def _build_full_scanners(
    config: ScanConfig,
) -> Dict[str, Any]:
    from onyx_cli.scanning.scanners import (
        AIAppScanner,
        BanditScanner,
        CheckovScanner,
        CodeQLScanner,
        DependencyGovernanceScanner,
        DetectSecretsScanner,
        GitLeaksScanner,
        LynisScanner,
        NucleiScanner,
        SafetyScanner,
        SemgrepScanner,
        SopsScanner,
        TrivyScanner,
        ZAPScanner,
    )

    classes = {
        "ai-app": AIAppScanner,
        "bandit": BanditScanner,
        "checkov": CheckovScanner,
        "codeql": CodeQLScanner,
        "dependency-governance": DependencyGovernanceScanner,
        "detect-secrets": DetectSecretsScanner,
        "gitleaks": GitLeaksScanner,
        "lynis": LynisScanner,
        "nuclei": NucleiScanner,
        "safety": SafetyScanner,
        "semgrep": SemgrepScanner,
        "sops": SopsScanner,
        "trivy": TrivyScanner,
        "zap": ZAPScanner,
    }
    return {name: scanner_class(config) for name, scanner_class in classes.items()}


def _provisionable_scanner_names(
    *,
    profile: str,
    requested: Optional[Sequence[str] | Dict[str, Any]],
    target_url: Optional[str],
    host_audit: bool,
    mode: str = "repository",
) -> List[str]:
    """Return selected scanners that will actually run and need tool checks."""
    if isinstance(requested, dict):
        names = _normalize_scanners([str(name) for name in requested])
    elif requested is not None:
        names = _normalize_scanners(requested)
    elif mode == "live":
        names = list(DAST_SCANNERS)
    elif profile == "full":
        names = list(FULL_SCANNERS)
    else:
        names = list(GATE_SCANNERS)
    if mode == "live":
        return [name for name in names if name in DAST_SCANNERS]
    if mode == "full_assessment":
        if requested is None:
            if profile != "full":
                names = [*GATE_SCANNERS, "nuclei", "zap"]
        return [
            name
            for name in names
            if not (name == "lynis" and not host_audit)
        ]
    return [
        name
        for name in names
        if name not in DAST_SCANNERS and name != "lynis"
    ]


@dataclass(frozen=True)
class _ScanSelectionPlan:
    mode: str
    validated_url: Optional[str]
    requested_names: Optional[List[str]]
    names: List[str]
    pre_skip_reasons: Dict[str, str]


def _requested_scanner_names(
    requested: Optional[Sequence[str] | Dict[str, Any]],
) -> Optional[List[str]]:
    if isinstance(requested, dict):
        return _normalize_scanners([str(name) for name in requested])
    if requested is not None:
        return _normalize_scanners(requested)
    return None


def _normalized_dict_scanner_map(
    requested: Dict[str, Any],
) -> Dict[str, Any]:
    scanner_map: Dict[str, Any] = {}
    for raw_name, scanner in requested.items():
        normalized = _normalize_scanner_name(str(raw_name))
        if normalized not in scanner_map:
            scanner_map[normalized] = scanner
    return scanner_map


def _validate_scan_selection(
    *,
    profile: str,
    requested: Optional[Sequence[str] | Dict[str, Any]],
    target_url: Optional[str],
    host_audit: bool,
    mode: str = "repository",
    authorized: bool = False,
) -> _ScanSelectionPlan:
    """Validate mode/target/authorization/scanner selection without building tools."""
    validated_url = _validate_target_url(target_url) if target_url else None
    requested_names = _requested_scanner_names(requested)
    pre_skip_reasons: Dict[str, str] = {}

    if mode == "live":
        if not validated_url:
            raise LocalScanError(
                "Live Application Scan requires --target-url with an authorized "
                "http(s) target URL."
            )
        if not authorized:
            raise LocalScanError(
                "Live Application Scan requires --authorize-target to confirm "
                "you own or are authorized to test the target."
            )
        names = requested_names or list(DAST_SCANNERS)
        disallowed = [name for name in names if name not in DAST_SCANNERS]
        if disallowed:
            raise LocalScanError(
                "Live Application Scan supports only DAST scanners (nuclei, zap): "
                + ", ".join(disallowed)
            )
        return _ScanSelectionPlan(
            mode=mode,
            validated_url=validated_url,
            requested_names=requested_names,
            names=names,
            pre_skip_reasons=pre_skip_reasons,
        )

    if mode == "full_assessment":
        if not validated_url:
            raise LocalScanError(
                "Full Security Assessment requires --target-url with the "
                "authorized deployment URL."
            )
        if not authorized:
            raise LocalScanError(
                "Full Security Assessment DAST requires --authorize-target to "
                "confirm you own or are authorized to test the target."
            )
        if isinstance(requested, dict):
            names = list(requested_names or [])
            if not any(name in DAST_SCANNERS for name in names):
                raise LocalScanError(
                    "Full Security Assessment requires at least one DAST scanner "
                    "(nuclei or zap)."
                )
            if "lynis" in names and not host_audit:
                raise LocalScanError(
                    "lynis requires --host-audit: host auditing needs explicit opt-in."
                )
            return _ScanSelectionPlan(
                mode=mode,
                validated_url=validated_url,
                requested_names=requested_names,
                names=names,
                pre_skip_reasons=pre_skip_reasons,
            )

        explicit = requested_names is not None
        if requested_names is not None:
            names = list(requested_names)
        elif profile == "full":
            names = list(FULL_SCANNERS)
        else:
            names = [*GATE_SCANNERS, "nuclei", "zap"]
        if not any(name in DAST_SCANNERS for name in names):
            raise LocalScanError(
                "Full Security Assessment requires at least one DAST scanner "
                "(nuclei or zap)."
            )
        selected: List[str] = []
        for name in names:
            if name == "lynis" and not host_audit:
                if explicit:
                    raise LocalScanError(
                        "lynis requires --host-audit: host auditing needs "
                        "explicit opt-in."
                    )
                pre_skip_reasons[name] = (
                    "requires --host-audit (host audit opt-in)"
                )
                continue
            selected.append(name)
        if not any(name in DAST_SCANNERS for name in selected):
            raise LocalScanError(
                "Full Security Assessment requires at least one DAST scanner "
                "(nuclei or zap)."
            )
        return _ScanSelectionPlan(
            mode=mode,
            validated_url=validated_url,
            requested_names=requested_names,
            names=selected,
            pre_skip_reasons=pre_skip_reasons,
        )

    # Repository Scan: static analysis only, never DAST or host audit.
    if validated_url:
        raise LocalScanError(
            "Repository Scan is static-only and does not use --target-url; "
            "use --mode live or --mode full_assessment with --authorize-target."
        )
    if host_audit:
        raise LocalScanError(
            "Lynis host audit requires --mode full_assessment with --target-url "
            "and --authorize-target."
        )
    if requested_names is not None:
        for name in requested_names:
            if name in DAST_SCANNERS:
                raise LocalScanError(
                    f"{name} requires --mode live or full_assessment with "
                    "--target-url and --authorize-target."
                )
            if name == "lynis":
                raise LocalScanError(
                    "lynis requires --mode full_assessment with --host-audit, "
                    "--target-url, and --authorize-target."
                )
        return _ScanSelectionPlan(
            mode=mode,
            validated_url=validated_url,
            requested_names=requested_names,
            names=list(requested_names),
            pre_skip_reasons=pre_skip_reasons,
        )
    if profile == "gate":
        return _ScanSelectionPlan(
            mode=mode,
            validated_url=validated_url,
            requested_names=None,
            names=list(GATE_SCANNERS),
            pre_skip_reasons=pre_skip_reasons,
        )
    for name in DAST_SCANNERS:
        pre_skip_reasons[name] = (
            "requires --mode full_assessment or --mode live with --target-url "
            "and --authorize-target (DAST needs an authorized target)"
        )
    pre_skip_reasons["lynis"] = (
        "requires --mode full_assessment with --host-audit, --target-url, and "
        "--authorize-target (host audit opt-in)"
    )
    return _ScanSelectionPlan(
        mode=mode,
        validated_url=validated_url,
        requested_names=None,
        names=[
            name
            for name in FULL_SCANNERS
            if name not in DAST_SCANNERS and name != "lynis"
        ],
        pre_skip_reasons=pre_skip_reasons,
    )


def _prepare_scan_selection(
    *,
    profile: str,
    requested: Optional[Sequence[str] | Dict[str, Any]],
    target_url: Optional[str],
    host_audit: bool,
    options: GateScanOptions,
    mode: str = "repository",
    authorized: bool = False,
) -> tuple[Dict[str, Any], Dict[str, str], Dict[str, str]]:
    """Build scanners, per-scanner targets, and pre-scan skip reasons."""
    plan = _validate_scan_selection(
        profile=profile,
        requested=requested,
        target_url=target_url,
        host_audit=host_audit,
        mode=mode,
        authorized=authorized,
    )
    validated_url = plan.validated_url
    pre_skip_reasons = dict(plan.pre_skip_reasons)

    if plan.mode == "live":
        if isinstance(requested, dict):
            scanner_map = {
                name: scanner
                for name, scanner in _normalized_dict_scanner_map(
                    requested
                ).items()
                if name in DAST_SCANNERS
            }
        else:
            config = _full_scan_config(
                options, target_url=validated_url, host_audit=False
            )
            full_map = _build_full_scanners(config)
            scanner_map = {name: full_map[name] for name in plan.names}
        scanner_targets = {name: validated_url for name in scanner_map}
        return scanner_map, scanner_targets, pre_skip_reasons

    if plan.mode == "full_assessment":
        if isinstance(requested, dict):
            scanner_map = _normalized_dict_scanner_map(requested)
        else:
            config = _full_scan_config(
                options, target_url=validated_url, host_audit=host_audit
            )
            full_map = _build_full_scanners(config)
            scanner_map = {name: full_map[name] for name in plan.names}
        scanner_targets = {
            name: validated_url
            for name in scanner_map
            if _normalize_scanner_name(str(name)) in DAST_SCANNERS
        }
        return scanner_map, scanner_targets, pre_skip_reasons

    # Repository Scan: static analysis only.
    if isinstance(requested, dict):
        return _normalized_dict_scanner_map(requested), {}, pre_skip_reasons
    if plan.requested_names is not None:
        config = _full_scan_config(options)
        full_map = _build_full_scanners(config)
        return (
            {name: full_map[name] for name in plan.names},
            {},
            pre_skip_reasons,
        )
    if profile == "gate":
        return build_gate_scanners(options), {}, pre_skip_reasons
    config = _full_scan_config(options)
    full_map = _build_full_scanners(config)
    return (
        {name: full_map[name] for name in plan.names},
        {},
        pre_skip_reasons,
    )


def run_local_scan(
    path: str | Path = ".",
    base: Optional[str] = None,
    staged: bool = False,
    fail_on: Sequence[str] = DEFAULT_FAIL_ON,
    fail_on_scan_error: bool = True,
    scanners: Optional[Sequence[str] | Dict[str, Any]] = None,
    profile: str = "gate",
    target_url: Optional[str] = None,
    host_audit: bool = False,
    auto_install: bool = True,
    mode: Optional[str] = None,
    authorize_target: bool = False,
    allow_incomplete: bool = False,
    progress_callback=None,
    snapshot_files: Optional[Dict[str, bytes]] = None,
    snapshot_suppression: Optional[bytes] = None,
) -> LocalScanResult:
    """Run a local scan using repository, live, or full-assessment mode.

    Selected scanners that are unavailable fail closed with status ``error``
    unless ``allow_incomplete`` or ``fail_on_scan_error`` permits degraded
    coverage. Mode/profile opt-ins such as DAST/host-audit pre-skips remain
    intentional skips rather than failures.

    Passing ``snapshot_files`` scans those exact file bytes instead of the
    working tree (used by hooks and committed-snapshot scans).
    """
    started = time.monotonic()
    normalized_profile = _normalize_profile(profile)
    normalized_mode = _resolve_scan_mode(
        mode, target_url=target_url, host_audit=host_audit
    )
    snapshot_mode = snapshot_files is not None
    live_dir: Optional[tempfile.TemporaryDirectory] = None
    if normalized_mode == "live":
        if base or staged:
            raise LocalScanError(
                "Live Application Scan cannot combine --base or --staged."
            )
        if snapshot_mode:
            raise LocalScanError(
                "Live Application Scan cannot combine with a snapshot scan."
            )
        live_dir = tempfile.TemporaryDirectory(prefix="onyx-live-")
        raw_root = Path(live_dir.name)
        root = raw_root
    else:
        raw_root = Path(path).resolve()
        if not raw_root.exists():
            raise LocalScanError(f"Path does not exist: {raw_root}")
        if not raw_root.is_dir():
            raise LocalScanError(f"Path is not a directory: {raw_root}")
        root = raw_root
    if snapshot_mode and (base or staged):
        raise LocalScanError("Snapshot scans cannot combine with --base or --staged.")

    try:
        plan = _validate_scan_selection(
            profile=normalized_profile,
            requested=scanners,
            target_url=target_url,
            host_audit=host_audit,
            mode=normalized_mode,
            authorized=authorize_target,
        )

        include_paths: Optional[Set[str]] = None
        changed_files_count: Optional[int] = None
        if snapshot_mode:
            changed_files_count = len(snapshot_files or {})
        elif normalized_mode != "live" and staged:
            if base:
                raise LocalScanError("--base and --staged cannot be combined")
            repo_root = repository_root(root)
            if repo_root is None:
                raise LocalScanError(
                    f"Changed-file scanning requires a Git work tree: {root}"
                )
            root = repo_root
            try:
                snapshot = index_snapshot(root)
            except SnapshotError as exc:
                raise LocalScanError(str(exc)) from exc
            snapshot_files = snapshot.files
            snapshot_suppression = snapshot.suppression
            changed_files_count = len(snapshot_files)
        elif normalized_mode != "live" and base:
            include_paths = git_changed_files(root, base=base, staged=False)
            root = repository_root(root) or root
            changed_files_count = len(include_paths)
        elif normalized_mode != "live":
            root = raw_root

        provisioning_errors: Dict[str, str] = {}
        if auto_install and not install_disabled():
            ensure_tools_for_scanners(
                plan.names,
                auto_install=True,
                errors=provisioning_errors,
            )
        configure_environment()

        options = local_gate_options()
        scanner_map, scanner_targets, pre_skip_reasons = _prepare_scan_selection(
            profile=normalized_profile,
            requested=scanners,
            target_url=target_url,
            host_audit=host_audit,
            options=options,
            mode=normalized_mode,
            authorized=authorize_target,
        )

        try:
            outcome = asyncio.run(
                run_gate_scan(
                    root,
                    scanners=scanner_map,
                    include_paths=include_paths,
                    options=options,
                    scanner_targets=scanner_targets or None,
                    progress_callback=progress_callback,
                    snapshot_files=snapshot_files,
                    snapshot_suppression=snapshot_suppression,
                )
            )
        except LocalScanError:
            raise
        except Exception as exc:
            detail = scrub_text(str(exc), limit=500) or type(exc).__name__
            raise LocalScanError(f"Local scan failed: {detail}") from exc

        scan_root = Path(outcome.scan_root) if outcome.scan_root else root
        try:
            findings = _sort_findings(
                [
                    _finding_payload(finding, scan_root)
                    for finding in outcome.findings
                ]
            )
        finally:
            discard_scan_mirror(outcome.scan_root)
        scanner_errors = list(outcome.scanner_errors)
        fail_on_values = list(fail_on)

        outcome_skips = list(getattr(outcome, "scanners_skipped", []))
        skip_reasons: Dict[str, str] = {}
        outcome_reasons = getattr(outcome, "skip_reasons", {}) or {}
        for name in outcome_skips:
            skip_reasons[name] = outcome_reasons.get(
                name, "not installed or not available on PATH"
            )
        for name, reason in outcome_reasons.items():
            skip_reasons.setdefault(name, reason)
        skip_reasons.update(pre_skip_reasons)

        skipped_names = list(
            dict.fromkeys([*pre_skip_reasons.keys(), *outcome_skips])
        )
        if provisioning_errors:
            for raw_name in scanner_map:
                name = _normalize_scanner_name(str(raw_name))
                if name is None or name not in skipped_names:
                    continue
                tool = SCANNER_TO_TOOL.get(name)
                if not tool:
                    continue
                for candidate in (tool, *TOOL_DEPENDENCIES.get(tool, ())):
                    detail = provisioning_errors.get(candidate)
                    if detail:
                        skip_reasons[name] = (
                            f"could not provision {candidate}: "
                            f"{scrub_text(detail, limit=240)}"
                        )
                        break

        if scanner_errors and fail_on_scan_error:
            status = "error"
        elif outcome_skips and not allow_incomplete:
            status = "error"
        elif any(
            finding["severity"] in fail_on_values for finding in findings
        ):
            status = "failed"
        else:
            status = "passed"

        result_root = (
            str(target_url) if normalized_mode == "live" else str(root)
        )
        return LocalScanResult(
            status=status,
            root=result_root,
            findings=findings,
            scanners_used=list(outcome.scanners_used),
            scanners_skipped=skipped_names,
            skip_reasons=skip_reasons,
            profile=normalized_profile,
            scan_mode=normalized_mode,
            scanner_errors=scanner_errors,
            changed_files=changed_files_count,
            fail_on=fail_on_values,
            duration_seconds=time.monotonic() - started,
            base=base,
            staged=staged,
        )
    finally:
        if live_dir is not None:
            live_dir.cleanup()


def print_result(result: LocalScanResult, *, no_color: bool = False) -> None:
    print(
        format_scan_result(
            result,
            color=supports_color(no_color=no_color),
            width=terminal_width(),
        )
    )


def _print_scan_error(exc: LocalScanError) -> None:
    message = safe_text(str(exc), limit=1000)
    print(f"ONYX scan error: {message}", file=sys.stderr)
    if "Path does not exist" in message or "Path is not a directory" in message:
        print("Try: onyx scan --path <project-directory>", file=sys.stderr)
    elif "Invalid --fail-on" in message or "Invalid severity value" in message:
        print(
            "Try: onyx scan --fail-on critical,high (or --fail-on none)",
            file=sys.stderr,
        )
    elif "Git work tree" in message:
        print(
            "Try: onyx scan --path <project-directory> (full scan) "
            "or run inside a Git repository for --staged/--base.",
            file=sys.stderr,
        )
    elif "Live Application Scan" in message and "--authorize-target" in message:
        print(
            "Try: onyx scan --mode live --target-url https://your-app.example "
            "--authorize-target",
            file=sys.stderr,
        )
    elif "--authorize-target" in message:
        print(
            "Try: onyx scan --mode full_assessment --target-url https://your-app.example "
            "--authorize-target",
            file=sys.stderr,
        )
    elif "--target-url" in message or "--mode" in message:
        print(
            "Try: onyx scan --mode live --target-url https://your-app.example "
            "--authorize-target (or --mode full_assessment with a repository)",
            file=sys.stderr,
        )
    elif "--host-audit" in message:
        print(
            "Try: onyx scan --mode full_assessment --host-audit --target-url "
            "https://your-app.example --authorize-target",
            file=sys.stderr,
        )


def _error_profile(profile: Optional[str]) -> str:
    try:
        return _normalize_profile(profile)
    except LocalScanError:
        return "gate"


def load_project_config(
    scan_path: str | Path,
    *,
    explicit_path: Optional[str] = None,
    use_config: bool = True,
) -> Dict[str, str]:
    """Load a small project scan config from ``.onyx.yaml``/``.onyx.yml``."""
    path: Optional[Path] = None
    if explicit_path:
        path = Path(explicit_path).expanduser()
        if not path.is_file():
            raise LocalScanError(f"Config file not found: {explicit_path}")
    elif not use_config:
        return {}
    else:
        root = Path(scan_path).expanduser()
        if not root.is_dir():
            return {}
        for name in CONFIG_FILE_NAMES:
            candidate = root / name
            if candidate.is_file():
                path = candidate
                break
        if path is None:
            return {}

    try:
        if path.stat().st_size > _CONFIG_MAX_BYTES:
            raise LocalScanError(
                f"Config file is too large (limit {_CONFIG_MAX_BYTES} bytes): {path}"
            )
        raw = path.read_text(encoding="utf-8")
    except LocalScanError:
        raise
    except OSError as exc:
        raise LocalScanError(f"Could not read config {path}: {exc}") from exc
    try:
        import yaml

        data = yaml.safe_load(raw)
    except Exception as exc:
        raise LocalScanError(
            f"Could not parse config {path}: {safe_text(exc, limit=200)}"
        ) from exc
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise LocalScanError(
            f"Scan config must be a YAML mapping: {path}"
        )
    unknown = sorted(
        str(key) for key in data if str(key) not in _CONFIG_KEYS
    )
    if unknown:
        raise LocalScanError(
            f"Unknown scan config key(s) in {path}: {', '.join(unknown)}"
        )
    config: Dict[str, str] = {}
    profile = data.get("profile")
    if profile is not None:
        if not isinstance(profile, str):
            raise LocalScanError(
                f"Invalid config key 'profile' in {path}: expected a string"
            )
        config["profile"] = profile
    for key in ("scanners", "fail_on"):
        value = data.get(key)
        if value is None:
            continue
        if isinstance(value, str):
            config[key] = value
        elif isinstance(value, list) and all(
            isinstance(item, str) for item in value
        ):
            config[key] = ",".join(value)
        else:
            raise LocalScanError(
                f"Invalid config key '{key}' in {path}: expected a string or "
                "list of strings"
            )
    return config


def _write_scan_output(path_value: str | Path, content: str) -> None:
    target = Path(path_value).expanduser()
    directory = target.parent if str(target.parent) else Path(".")
    if not directory.is_dir():
        raise OSError(f"output directory does not exist: {directory}")
    if target.exists() and target.is_dir():
        raise OSError(f"output path is a directory: {target}")
    descriptor, temporary = tempfile.mkstemp(
        prefix=f".{target.name}.onyx-",
        suffix=".tmp",
        dir=str(directory),
    )
    tmp_path = Path(temporary)
    try:
        with os.fdopen(
            descriptor, "w", encoding="utf-8", newline="\n"
        ) as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise


def _render_scan_output(
    result: LocalScanResult,
    output_format: str,
    *,
    error: Optional[str] = None,
    no_color: bool = False,
    output_file: bool = False,
) -> str:
    if output_format == "json":
        payload = result.as_dict()
        if error is not None:
            payload["error"] = error
        return json.dumps(payload, indent=2)
    if output_format == "sarif":
        from onyx_cli.sarif import build_scan_sarif

        return json.dumps(build_scan_sarif(result, error=error), indent=2)
    return format_scan_result(
        result,
        color=supports_color(
            no_color=no_color or output_file
        ),
        width=80 if output_file else terminal_width(),
    )


def _emit_scan_output(content: str, output_path: Optional[str]) -> None:
    if output_path:
        try:
            _write_scan_output(output_path, content.rstrip("\n") + "\n")
        except OSError as exc:
            raise LocalScanError(
                f"Could not write scan report: {safe_text(exc, limit=300)}"
            ) from exc
    else:
        print(content)


def _scan_progress_callback(
    *,
    verbose: bool,
    quiet: bool,
    stream=None,
):
    if quiet or not verbose:
        return None
    target = sys.stderr if stream is None else stream
    if not bool(getattr(target, "isatty", lambda: False)()):
        return None

    def report(event: Any) -> None:
        if not isinstance(event, dict):
            return
        message = event.get("message")
        if not message:
            return
        print(
            f"ONYX: {safe_text(message, limit=300)}",
            file=target,
            flush=True,
        )

    return report


def run_scan_command(args: Any) -> int:
    raw_json = bool(getattr(args, "json_output", False))
    requested_format = getattr(args, "format", None)
    output_format = "json" if raw_json else (requested_format or "text")
    output_path = getattr(args, "output", None)
    no_color = bool(getattr(args, "no_color", False))
    verbose = bool(getattr(args, "verbose", False))
    quiet = bool(getattr(args, "quiet", False))
    path = getattr(args, "path", None) or "."
    effective_profile = getattr(args, "profile", None) or "gate"
    stderr_stream = sys.stderr

    try:
        if output_format not in SCAN_FORMATS:
            raise LocalScanError(
                f"Unknown scan format: {output_format}. "
                f"Use one of: {', '.join(SCAN_FORMATS)}."
            )
        if raw_json and requested_format not in (None, "json"):
            raise LocalScanError(
                "--json cannot be combined with --format "
                f"{requested_format}"
            )
        config = load_project_config(
            path,
            explicit_path=getattr(args, "config", None),
            use_config=not bool(getattr(args, "no_config", False)),
        )
        profile_value = getattr(args, "profile", None)
        if profile_value is None:
            profile_value = config.get("profile") or "gate"
        fail_on_value = getattr(args, "fail_on", None)
        if fail_on_value is None:
            fail_on_value = config.get("fail_on")
        scanners_value = getattr(args, "scanners", None)
        if scanners_value is None:
            scanners_value = config.get("scanners")
        effective_profile = profile_value or "gate"
        fail_on = parse_fail_on(fail_on_value)
        selected_scanners = parse_scanners(scanners_value)
        profile = effective_profile
        mode = getattr(args, "mode", None)
        target_url = getattr(args, "target_url", None)
        authorize_target = bool(getattr(args, "authorize_target", False))
        allow_incomplete = bool(
            getattr(args, "allow_incomplete", False)
        )
        progress_callback = _scan_progress_callback(
            verbose=verbose,
            quiet=quiet,
            stream=stderr_stream,
        )
        if (
            not quiet
            and output_format == "text"
            and bool(getattr(stderr_stream, "isatty", lambda: False)())
        ):
            if str(mode or "").strip().lower() == "live":
                print(
                    "ONYX: scanning live target...",
                    file=stderr_stream,
                    flush=True,
                )
            else:
                print(
                    "ONYX: scanning local source...",
                    file=stderr_stream,
                    flush=True,
                )
        result = run_local_scan(
            path=path,
            base=getattr(args, "base", None),
            staged=getattr(args, "staged", False),
            fail_on=fail_on,
            fail_on_scan_error=not bool(
                getattr(args, "allow_scan_errors", False)
            ),
            scanners=selected_scanners,
            profile=profile,
            target_url=target_url,
            host_audit=bool(getattr(args, "host_audit", False)),
            auto_install=not bool(getattr(args, "no_install", False)),
            mode=mode,
            authorize_target=authorize_target,
            allow_incomplete=allow_incomplete,
            progress_callback=progress_callback,
        )
    except LocalScanError as exc:
        _print_scan_error(exc)
        if output_format in ("json", "sarif"):
            try:
                error_mode = _normalize_scan_mode(
                    getattr(args, "mode", None)
                ) or "repository"
            except LocalScanError:
                error_mode = "repository"
            error_text = safe_text(scrub_text(exc, limit=500))
            error_result = LocalScanResult(
                status="error",
                root=str(
                    getattr(args, "path", None)
                    or getattr(args, "target_url", None)
                    or "."
                ),
                profile=_error_profile(effective_profile),
                scan_mode=error_mode,
                base=getattr(args, "base", None),
                staged=getattr(args, "staged", False),
            )
            try:
                rendered = _render_scan_output(
                    error_result,
                    output_format,
                    error=error_text,
                    no_color=no_color,
                    output_file=bool(output_path),
                )
                _emit_scan_output(rendered, output_path)
            except LocalScanError as write_exc:
                print(
                    f"ONYX scan error: {safe_text(write_exc, limit=500)}",
                    file=sys.stderr,
                )
        return EXIT_ERROR

    try:
        rendered = _render_scan_output(
            result,
            output_format,
            no_color=no_color,
            output_file=bool(output_path),
        )
        _emit_scan_output(rendered, output_path)
    except LocalScanError as exc:
        print(
            f"ONYX scan error: {safe_text(exc, limit=500)}",
            file=sys.stderr,
        )
        return EXIT_ERROR
    return result.exit_code
