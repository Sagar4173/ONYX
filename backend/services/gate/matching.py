"""Finding keys, deduplication, and base/head comparison for the gate."""
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence, Set, Tuple

from models.base import SeverityLevel
from models.gate import GateFinding
from services.gate.diff import normalize_relative_path
from services.scanning.base.models import Finding

_SEVERITY_ORDER = {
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


@dataclass
class ComparisonResult:
    new_findings: List[GateFinding] = field(default_factory=list)
    existing_count: int = 0
    fixed_count: int = 0
    scoped_base_count: int = 0
    scoped_head_count: int = 0
    ignored_findings: int = 0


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


def dedupe_findings(findings: Sequence[Finding], root: str | Path) -> List[Finding]:
    """Drop exact duplicates within one scan.

    Identity is (rule id, relative file, line, title). Findings without a usable
    path cannot be deduplicated safely and are kept.
    """
    seen = set()
    result: List[Finding] = []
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


def compare_findings(
    base_findings: Sequence[Finding],
    base_root: str | Path,
    head_findings: Sequence[Finding],
    head_root: str | Path,
    changed_files: Set[str],
) -> ComparisonResult:
    """Compare scoped findings with a count-based multiset difference.

    A line shift does not create a new finding. A second instance of the same
    rule in the same file does. Head findings outside the changed-file set are
    counted as ignored; base findings outside it are not compared at all.
    """
    result = ComparisonResult()

    base_counts: Counter[FindingKey] = Counter()
    for finding in base_findings:
        key = finding_key(finding, base_root)
        if key is None or key.file not in changed_files:
            continue
        base_counts[key] += 1

    head_counts: Counter[FindingKey] = Counter()
    scoped_head: List[Tuple[FindingKey, Finding]] = []
    for finding in head_findings:
        key = finding_key(finding, head_root)
        if key is None or key.file not in changed_files:
            result.ignored_findings += 1
            continue
        head_counts[key] += 1
        scoped_head.append((key, finding))

    result.scoped_base_count = sum(base_counts.values())
    result.scoped_head_count = len(scoped_head)
    new_counts = head_counts - base_counts
    result.existing_count = sum((base_counts & head_counts).values())
    result.fixed_count = sum((base_counts - head_counts).values())

    remaining = Counter(new_counts)
    new_findings: List[GateFinding] = []
    for key, finding in scoped_head:
        if remaining.get(key, 0) <= 0:
            continue
        remaining[key] -= 1
        new_findings.append(_to_gate_finding(finding, key))

    new_findings.sort(
        key=lambda item: (
            _SEVERITY_ORDER.get(item.severity, 99),
            item.file,
            item.line,
            item.rule_id,
        )
    )
    result.new_findings = new_findings
    return result


def _to_gate_finding(finding: Finding, key: FindingKey) -> GateFinding:
    severity = finding.severity
    if not isinstance(severity, SeverityLevel):
        severity = SeverityLevel(severity)
    return GateFinding(
        rule_id=key.rule_id,
        title=(finding.title or key.rule_id)[:200],
        description=(finding.description or "")[:500],
        severity=severity,
        source=finding.source,
        file=key.file,
        line=finding_line(finding),
    )
