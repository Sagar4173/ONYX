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

from onyx_cli.finding_keys import finding_key, finding_line
from onyx_cli.gate_scanner import GateScanOptions, discard_scan_mirror, run_gate_scan
from onyx_cli.scan_report import format_scan_result
from onyx_cli.scanning.base.models import Finding
from onyx_cli.scrub import scrub_text
from onyx_cli.terminal import safe_text, supports_color, terminal_width
from onyx_cli.tool_paths import path_tool, resolve_tool, unavailable_tool_path

SEVERITIES = ("critical", "high", "medium", "low", "info")
DEFAULT_FAIL_ON = ("critical", "high")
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
        return {
            "schema_version": 1,
            "status": self.status,
            "exit_code": self.exit_code,
            "path": self.root,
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
                "scanner_errors": list(self.scanner_errors),
            },
            "findings": list(self.findings),
            "scanners_used": list(self.scanners_used),
            "scanners_skipped": list(self.scanners_skipped),
            "scanner_errors": list(self.scanner_errors),
        }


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
        "title": (finding.title or "")[:200],
        "description": (finding.description or "")[:1000],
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


def run_local_scan(
    path: str | Path = ".",
    base: Optional[str] = None,
    staged: bool = False,
    fail_on: Sequence[str] = DEFAULT_FAIL_ON,
    fail_on_scan_error: bool = True,
    scanners: Optional[Dict[str, Any]] = None,
) -> LocalScanResult:
    """Run the gate profile against a local directory."""
    started = time.monotonic()
    raw_root = Path(path).resolve()
    if not raw_root.exists():
        raise LocalScanError(f"Path does not exist: {raw_root}")
    if not raw_root.is_dir():
        raise LocalScanError(f"Path is not a directory: {raw_root}")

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
                scanners=scanners,
                include_paths=include_paths,
                options=local_gate_options(),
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
        scanners_skipped=list(getattr(outcome, "scanners_skipped", [])),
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


def run_scan_command(args: Any) -> int:
    json_output = getattr(args, "json_output", False)
    try:
        fail_on = parse_fail_on(getattr(args, "fail_on", None))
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
        )
    except LocalScanError as exc:
        _print_scan_error(exc)
        if json_output:
            result = LocalScanResult(
                status="error",
                root=str(args.path),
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
