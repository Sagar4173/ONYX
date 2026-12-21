"""Finding keys and per-scan deduplication shared by local and server gates."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence

from onyx_cli.gate_diff import normalize_relative_path
from onyx_cli.models import SeverityLevel
from onyx_cli.scanning.base.models import Finding

SEVERITY_ORDER = {
    SeverityLevel.CRITICAL: 0,
    SeverityLevel.HIGH: 1,
    SeverityLevel.MEDIUM: 2,
    SeverityLevel.LOW: 3,
    SeverityLevel.INFO: 4,
}


@dataclass(frozen=True)
class FindingKey:
    rule_id: str
    file: str


def finding_line(finding: Finding) -> int:
    """Read a line number from the inconsistent scanner location shapes."""
    location = finding.location or {}
    for key in ("line", "line_start", "line_number"):
        value = location.get(key)
        if value in (None, ""):
            continue
        try:
            line = int(value)
        except (TypeError, ValueError):
            continue
        if line >= 0:
            return line
    return 0


def finding_key(finding: Finding, root: str | Path) -> Optional[FindingKey]:
    """Build the gate matching key, or None when the path is unusable."""
    location = finding.location or {}
    raw_path = location.get("file") or location.get("file_path") or ""
    normalized = normalize_relative_path(str(raw_path), root)
    if not normalized:
        return None
    rule_id = (finding.rule_id or finding.title or "unknown").strip() or "unknown"
    return FindingKey(rule_id=rule_id, file=normalized)


def dedupe_findings(findings: Sequence[Finding], root: str | Path) -> list[Finding]:
    """Drop exact duplicates within one scan.

    Identity is (rule id, relative file, line, title). Findings without a usable
    path cannot be deduplicated safely and are kept.
    """
    seen = set()
    result: list[Finding] = []
    for finding in findings:
        key = finding_key(finding, root)
        if key is None:
            result.append(finding)
            continue
        dedupe_key = (
            key.rule_id,
            key.file,
            finding_line(finding),
            (finding.title or "").strip(),
        )
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        result.append(finding)
    return result
