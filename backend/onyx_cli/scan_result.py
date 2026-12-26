"""Shared result model for local ONYX scans."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

SEVERITIES = ("critical", "high", "medium", "low", "info")
EXIT_PASSED = 0
EXIT_FAILED = 1
EXIT_ERROR = 2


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
    scan_mode: str = "repository"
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
            "scan_mode": self.scan_mode,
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
