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

from services.gate.matching import finding_key, finding_line
from services.gate.scanner import discard_scan_mirror, run_gate_scan
from services.scanning.base.models import Finding
from utils.scrub import scrub_text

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

    @property
    def exit_code(self) -> int:
        return {
            "passed": EXIT_PASSED,
            "failed": EXIT_FAILED,
            "error": EXIT_ERROR,
        }.get(self.status, EXIT_ERROR)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "exit_code": self.exit_code,
            "path": self.root,
            "changed_files": self.changed_files,
            "fail_on": list(self.fail_on),
            "duration_seconds": round(self.duration_seconds, 3),
            "findings": list(self.findings),
            "scanners_used": list(self.scanners_used),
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
    try:
        return subprocess.run(
            ["git", "-C", str(root), *args],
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
        scanner_errors=scanner_errors,
        changed_files=(
            len(include_paths) if include_paths is not None else None
        ),
        fail_on=fail_on_values,
        duration_seconds=time.monotonic() - started,
    )


def print_result(result: LocalScanResult) -> None:
    print(f"ONYX local scan: {result.status.upper()}")
    print(f"Path: {result.root}")
    if result.changed_files is None:
        print("Scope: all files")
    else:
        print(f"Scope: {result.changed_files} changed file(s)")
    counts = {severity: 0 for severity in SEVERITIES}
    for finding in result.findings:
        severity = finding.get("severity", "")
        if severity in counts:
            counts[severity] += 1
    count_text = ", ".join(
        f"{severity} {counts[severity]}"
        for severity in SEVERITIES
        if counts[severity]
    )
    print(
        f"Findings: {len(result.findings)}"
        + (f" ({count_text})" if count_text else "")
    )
    if result.fail_on:
        print(f"Fail on: {', '.join(result.fail_on)}")
    if result.scanners_used:
        print(f"Scanners: {', '.join(result.scanners_used)}")

    if result.findings:
        print()
        for finding in result.findings:
            location = finding.get("file") or "?"
            if finding.get("line"):
                location += f":{finding['line']}"
            print(
                f"[{str(finding.get('severity', '')).upper()}] "
                f"{finding.get('rule_id', '')} {location} - "
                f"{finding.get('title', '')}"
            )

    if result.scanner_errors:
        print()
        print("Scanner errors:")
        for error in result.scanner_errors:
            print(f"  - {error}")


def run_scan_command(args: Any) -> int:
    try:
        fail_on = parse_fail_on(getattr(args, "fail_on", None))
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
        print(f"ONYX scan error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    if getattr(args, "json_output", False):
        print(json.dumps(result.as_dict(), indent=2))
    else:
        print_result(result)
    return result.exit_code
