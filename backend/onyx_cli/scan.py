"""Local repository scans using the fixed gate scanner profile.

Imported lazily by :mod:`cli.onyx` so the CI ``gate`` client keeps working in
runners that do not install backend dependencies.
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
from dataclasses import dataclass, field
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
from onyx_cli.scan_report import format_scan_result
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

SEVERITIES = ("critical", "high", "medium", "low", "info")
DEFAULT_FAIL_ON = ("critical", "high")
PROFILES = ("gate", "full")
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
EXIT_PASSED = 0
EXIT_FAILED = 1
EXIT_ERROR = 2


class LocalScanError(Exception):
    """An expected local-scan failure worth exit code 2."""


@dataclass
class LocalScanResult:
    status: str
    root: str
    findings: List[Dict[str, Any]] = field(default_factory=list)
    scanners_used: List[str] = field(default_factory=list)
    scanner_errors: List[str] = field(default_factory=list)
    changed_files: Optional[int] = None
    fail_on: List[str] = field(default_factory=list)
    duration_seconds: float = 0.0
    scanners_skipped: List[str] = field(default_factory=list)
    skip_reasons: Dict[str, str] = field(default_factory=dict)
    profile: str = "gate"
    base: Optional[str] = None
    staged: bool = False

    @property
    def exit_code(self) -> int:
        return {
            "passed": EXIT_PASSED,
            "failed": EXIT_FAILED,
            "error": EXIT_ERROR,
        }.get(self.status, EXIT_ERROR)

    def _scope(self) -> Dict[str, Any]:
        if self.base:
            mode = "changed"
        elif self.staged:
            mode = "staged"
        elif self.changed_files is not None:
            mode = "changed"
        else:
            mode = "all"
        return {
            "mode": mode,
            "base": self.base,
            "staged": self.staged,
            "changed_files": self.changed_files,
        }

    def as_dict(self) -> Dict[str, Any]:
        by_severity = {severity: 0 for severity in SEVERITIES}
        for finding in self.findings:
            severity = finding.get("severity", "")
            if severity in by_severity:
                by_severity[severity] += 1
        blocking = sum(
            by_severity.get(severity, 0) for severity in self.fail_on
        )
        skip_reasons = dict(self.skip_reasons)
        return {
            "schema_version": 1,
            "status": self.status,
            "exit_code": self.exit_code,
            "path": self.root,
            "profile": self.profile,
            "scope": self._scope(),
            "changed_files": self.changed_files,
            "fail_on": list(self.fail_on),
            "policy": {"fail_on": list(self.fail_on)},
            "duration_seconds": round(self.duration_seconds, 3),
            "summary": {
                "total": len(self.findings),
                "blocking": blocking,
                "by_severity": by_severity,
            },
            "coverage": {
                "complete": self.status != "error"
                and bool(self.scanners_used)
                and not (self.scanners_skipped or self.scanner_errors),
                "scanners_used": list(self.scanners_used),
                "scanners_skipped": list(self.scanners_skipped),
                "skip_reasons": skip_reasons,
                "scanner_errors": list(self.scanner_errors),
            },
            "findings": list(self.findings),
            "scanners_used": list(self.scanners_used),
            "scanners_skipped": list(self.scanners_skipped),
            "skip_reasons": skip_reasons,
            "scanner_errors": list(self.scanner_errors),
        }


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
) -> List[str]:
    """Return selected scanners that will actually run and need tool checks."""
    if isinstance(requested, dict):
        names = _normalize_scanners([str(name) for name in requested])
    elif requested is not None:
        names = _normalize_scanners(requested)
    elif profile == "full":
        names = list(FULL_SCANNERS)
    else:
        names = list(GATE_SCANNERS)
    selected: List[str] = []
    for name in names:
        if name in DAST_SCANNERS and not target_url:
            continue
        if name == "lynis" and not host_audit:
            continue
        selected.append(name)
    return selected


def _prepare_scan_selection(
    *,
    profile: str,
    requested: Optional[Sequence[str] | Dict[str, Any]],
    target_url: Optional[str],
    host_audit: bool,
    options: GateScanOptions,
) -> tuple[Dict[str, Any], Dict[str, str], Dict[str, str]]:
    """Build scanners, per-scanner targets, and pre-scan skip reasons."""
    validated_url = _validate_target_url(target_url) if target_url else None
    pre_skip_reasons: Dict[str, str] = {}

    if isinstance(requested, dict):
        names = _normalize_scanners([str(name) for name in requested.keys()])
        scanner_map: Dict[str, Any] = {}
        for raw_name, scanner in requested.items():
            normalized = _normalize_scanner_name(str(raw_name))
            if normalized not in scanner_map:
                scanner_map[normalized] = scanner
        explicit = True
        for name in names:
            if name in DAST_SCANNERS and not validated_url:
                raise LocalScanError(
                    f"{name} requires --target-url: DAST scanners need a reachable target."
                )
            if name == "lynis" and not host_audit:
                raise LocalScanError(
                    "lynis requires --host-audit: host auditing needs explicit opt-in."
                )
    else:
        if requested is not None:
            names = _normalize_scanners(requested)
            explicit = True
        elif profile == "full":
            names = list(FULL_SCANNERS)
            explicit = False
        else:
            names = list(GATE_SCANNERS)
            explicit = False

        if (
            profile == "gate"
            and not explicit
            and not host_audit
            and validated_url is None
        ):
            scanner_map = build_gate_scanners(options)
        else:
            config = _full_scan_config(
                options, target_url=validated_url, host_audit=host_audit
            )
            full_map = _build_full_scanners(config)
            if explicit:
                selected: List[str] = []
                for name in names:
                    if name in DAST_SCANNERS and not validated_url:
                        raise LocalScanError(
                            f"{name} requires --target-url: DAST scanners need a reachable target."
                        )
                    if name == "lynis" and not host_audit:
                        raise LocalScanError(
                            "lynis requires --host-audit: host auditing needs explicit opt-in."
                        )
                    selected.append(name)
                names = selected
            else:
                selected = []
                for name in names:
                    if name in DAST_SCANNERS and not validated_url:
                        pre_skip_reasons[name] = (
                            "requires --target-url (DAST needs a reachable target)"
                        )
                        continue
                    if name == "lynis" and not host_audit:
                        pre_skip_reasons[name] = (
                            "requires --host-audit (host audit opt-in)"
                        )
                        continue
                    selected.append(name)
                names = selected
            scanner_map = {name: full_map[name] for name in names}

    scanner_targets: Dict[str, str] = {}
    if validated_url:
        for name in scanner_map:
            if _normalize_scanner_name(str(name)) in DAST_SCANNERS:
                scanner_targets[name] = validated_url
    return scanner_map, scanner_targets, pre_skip_reasons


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
) -> LocalScanResult:
    """Run a local repository scan with the gate or full scanner profile."""
    started = time.monotonic()
    normalized_profile = _normalize_profile(profile)
    raw_root = Path(path).resolve()
    if not raw_root.exists():
        raise LocalScanError(f"Path does not exist: {raw_root}")
    if not raw_root.is_dir():
        raise LocalScanError(f"Path is not a directory: {raw_root}")

    provisioning_errors: Dict[str, str] = {}
    if auto_install and not install_disabled():
        validated_target = None
        if target_url:
            try:
                validated_target = _validate_target_url(target_url)
            except LocalScanError:
                validated_target = None
        provision_names = _provisionable_scanner_names(
            profile=normalized_profile,
            requested=scanners,
            target_url=validated_target,
            host_audit=host_audit,
        )
        ensure_tools_for_scanners(
            provision_names,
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
    )

    if base or staged:
        include_paths: Optional[Set[str]] = git_changed_files(
            raw_root, base=base, staged=staged
        )
        root = repository_root(raw_root) or raw_root
    else:
        include_paths = None
        root = raw_root

    try:
        outcome = asyncio.run(
            run_gate_scan(
                root,
                scanners=scanner_map,
                include_paths=include_paths,
                options=options,
                scanner_targets=scanner_targets or None,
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
    elif any(
        finding["severity"] in fail_on_values for finding in findings
    ):
        status = "failed"
    else:
        status = "passed"

    return LocalScanResult(
        status=status,
        root=str(root),
        findings=findings,
        scanners_used=list(outcome.scanners_used),
        scanners_skipped=skipped_names,
        skip_reasons=skip_reasons,
        profile=normalized_profile,
        scanner_errors=scanner_errors,
        changed_files=(
            len(include_paths) if include_paths is not None else None
        ),
        fail_on=fail_on_values,
        duration_seconds=time.monotonic() - started,
        base=base,
        staged=staged,
    )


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
    elif "--target-url" in message:
        print(
            "Try: onyx scan --profile full --target-url https://example.com",
            file=sys.stderr,
        )
    elif "--host-audit" in message:
        print(
            "Try: onyx scan --scanners lynis --host-audit (audits this host)",
            file=sys.stderr,
        )


def _error_profile(profile: Optional[str]) -> str:
    try:
        return _normalize_profile(profile)
    except LocalScanError:
        return "gate"


def run_scan_command(args: Any) -> int:
    json_output = getattr(args, "json_output", False)
    try:
        fail_on = parse_fail_on(getattr(args, "fail_on", None))
        selected_scanners = parse_scanners(getattr(args, "scanners", None))
        profile = getattr(args, "profile", "gate") or "gate"
        if not json_output and sys.stderr.isatty():
            print("ONYX: scanning local source...", file=sys.stderr, flush=True)
        result = run_local_scan(
            path=args.path,
            base=getattr(args, "base", None),
            staged=getattr(args, "staged", False),
            fail_on=fail_on,
            fail_on_scan_error=not getattr(
                args, "allow_scan_errors", False
            ),
            scanners=selected_scanners,
            profile=profile,
            target_url=getattr(args, "target_url", None),
            host_audit=bool(getattr(args, "host_audit", False)),
            auto_install=not bool(getattr(args, "no_install", False)),
        )
    except LocalScanError as exc:
        _print_scan_error(exc)
        if json_output:
            result = LocalScanResult(
                status="error",
                root=str(args.path),
                profile=_error_profile(getattr(args, "profile", "gate")),
                base=getattr(args, "base", None),
                staged=getattr(args, "staged", False),
            )
            print(json.dumps({
                **result.as_dict(),
                "error": safe_text(scrub_text(exc, limit=500)),
            }, indent=2))
        return EXIT_ERROR

    if json_output:
        print(json.dumps(result.as_dict(), indent=2))
    else:
        print_result(result, no_color=getattr(args, "no_color", False))
    return result.exit_code
