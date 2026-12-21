"""Finding keys, deduplication, and base/head comparison for the gate."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Sequence, Set, Tuple

from models.gate import GateFinding

from onyx_cli.finding_keys import (
    SEVERITY_ORDER as _SEVERITY_ORDER,
    FindingKey,
    dedupe_findings,
    finding_key,
    finding_line,
)
from onyx_cli.models import SeverityLevel
from onyx_cli.scanning.base.models import Finding

__all__ = [
    "ComparisonResult",
    "FindingKey",
    "compare_findings",
    "dedupe_findings",
    "finding_key",
    "finding_line",
]


@dataclass
class ComparisonResult:
    new_findings: List[GateFinding] = field(default_factory=list)
    existing_count: int = 0
    fixed_count: int = 0
    scoped_base_count: int = 0
    scoped_head_count: int = 0
    ignored_findings: int = 0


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
