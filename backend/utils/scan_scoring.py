"""Shared security scoring and scan coverage helpers.

Scores and coverage are derived deterministically from stored findings and
scanner metadata so report listings, project statistics, and the dashboard
agree on the same numbers.
"""
from typing import Any, Dict, Iterable, Mapping, Optional

from utils.scan_selection import (
    ALL_STAGE_TYPES,
    CANONICAL_SCANNER_CATEGORIES,
    PROJECT_SCANNER_NAMES,
)

SEVERITY_WEIGHTS: Dict[str, int] = {
    "critical": 25,
    "high": 15,
    "medium": 5,
    "low": 1,
}

COMPLIANCE_WEIGHTS: Dict[str, int] = {
    "critical": 20,
    "high": 10,
}

# Tools implemented by the repository scanner for each stage.
STAGE_EXPECTED_TOOLS: Dict[str, tuple] = {
    "sast": ("bandit", "custom", "ai-app"),
    "secrets": ("detect-secrets",),
    "dependency": ("safety",),
}

# Stages exposed by the Attack Surface radar. Container, IaC, and DAST are
# reported as 0 until those engines are wired into the repository scan path.
COVERAGE_STAGES = ("sast", "secrets", "deps", "container", "iac", "dast")

_STAGE_TO_COVERAGE_KEY = {
    "sast": "sast",
    "secrets": "secrets",
    "dependency": "deps",
    "deps": "deps",
    "container": "container",
    "iac": "iac",
    "dast": "dast",
}


def _number(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if number != number or number in (float("inf"), float("-inf")):
        return 0.0
    return number


def _severity_map(findings_by_severity: Any) -> Mapping[str, Any]:
    return findings_by_severity if isinstance(findings_by_severity, Mapping) else {}


def _bounded_score(penalty: float) -> float:
    """Map a weighted finding penalty to a non-linear 0-100 score.

    Linear penalties bottom out at zero after a handful of findings, which
    makes larger reports indistinguishable. This bounded curve keeps the score
    responsive at low counts and still trends toward zero for severe volume.
    """
    safe_penalty = max(0.0, penalty)
    return round(100.0 / (1.0 + safe_penalty / 100.0), 1)


def calculate_security_score(findings_by_severity: Any) -> float:
    """Return a 0-100 security score using the shared severity weights."""
    severity = _severity_map(findings_by_severity)
    penalty = sum(
        _number(severity.get(key)) * weight
        for key, weight in SEVERITY_WEIGHTS.items()
    )
    return _bounded_score(penalty)


def calculate_compliance_score(findings_by_severity: Any) -> float:
    """Return a 0-100 compliance score focused on critical/high findings."""
    severity = _severity_map(findings_by_severity)
    penalty = sum(
        _number(severity.get(key)) * weight
        for key, weight in COMPLIANCE_WEIGHTS.items()
    )
    return _bounded_score(penalty)


def _metadata_for(report: Any) -> Mapping[str, Any]:
    if isinstance(report, Mapping):
        metadata = report.get("metadata")
    else:
        metadata = getattr(report, "metadata", None)
    return metadata if isinstance(metadata, Mapping) else {}


def _severities_for(report: Any) -> Mapping[str, Any]:
    if isinstance(report, Mapping):
        severities = report.get("findings_by_severity")
    else:
        severities = getattr(report, "findings_by_severity", None)
    return _severity_map(severities)


def report_security_score(report: Any) -> Optional[float]:
    """Return the stored score or derive it from the report's severity counts."""
    metadata = _metadata_for(report)
    stored = metadata.get("security_score")
    severities = _severities_for(report)
    if isinstance(stored, (int, float)) and not isinstance(stored, bool) and stored > 0:
        return max(0.0, min(100.0, float(stored)))
    # Legacy linear scores could floor at 0 even with modest findings. Recompute
    # zero/missing scores with the bounded scoring curve.
    if severities:
        return calculate_security_score(severities)
    if isinstance(stored, (int, float)) and not isinstance(stored, bool):
        return max(0.0, min(100.0, float(stored)))
    return None


def calculate_stage_coverage(
    scan_types: Optional[Iterable[str]],
    tools_used: Optional[Iterable[str]] = None,
    failed_tools: Optional[Iterable[str]] = None,
) -> Dict[str, float]:
    """Return per-stage tool coverage percentages (0-100).

    A stage that was not selected reports 0. When the scanner reports
    ``tools_used`` explicitly, only those tools count as completed; otherwise
    every expected tool that is not in ``failed_tools`` counts.
    """
    selected = set(scan_types or STAGE_EXPECTED_TOOLS.keys())
    used_set = set(tools_used) if tools_used is not None else None
    failed_set = set(failed_tools or [])

    coverage: Dict[str, float] = {
        "sast": 0.0,
        "secrets": 0.0,
        "deps": 0.0,
        "container": 0.0,
        "iac": 0.0,
        "dast": 0.0,
    }
    for stage, expected_tools in STAGE_EXPECTED_TOOLS.items():
        if stage not in selected or not expected_tools:
            continue
        if used_set is not None:
            completed = sum(1 for tool in expected_tools if tool in used_set)
        else:
            completed = sum(1 for tool in expected_tools if tool not in failed_set)
        key = _STAGE_TO_COVERAGE_KEY.get(stage, stage)
        coverage[key] = round(100.0 * completed / len(expected_tools), 1)
    return coverage


def scanner_categories(selected_scanners: Optional[Iterable[str]]) -> list[str]:
    """Return stage categories covered by a canonical scanner selection."""
    selected = [str(name) for name in (selected_scanners or [])]
    categories = {
        CANONICAL_SCANNER_CATEGORIES.get(name)
        for name in selected
        if name in CANONICAL_SCANNER_CATEGORIES
    }
    return [stage for stage in ALL_STAGE_TYPES if stage in categories]


def calculate_scanner_coverage(
    selected_scanners: Optional[Iterable[str]],
    tools_used: Optional[Iterable[str]] = None,
    failed_scanners: Optional[Iterable[str]] = None,
) -> Dict[str, float]:
    """Return per-stage coverage from a canonical scanner selection."""
    selected = list(dict.fromkeys(str(n) for n in (selected_scanners or [])))
    used = set(str(n) for n in (tools_used or []))
    failed = set(str(n) for n in (failed_scanners or []))
    coverage: Dict[str, float] = {
        "sast": 0.0,
        "secrets": 0.0,
        "deps": 0.0,
        "container": 0.0,
        "iac": 0.0,
        "dast": 0.0,
    }
    grouped: Dict[str, list[str]] = {}
    for name in selected:
        category = CANONICAL_SCANNER_CATEGORIES.get(name)
        if category:
            grouped.setdefault(category, []).append(name)
    key_map = {"dependency": "deps"}
    for category, expected in grouped.items():
        if not expected:
            continue
        completed = sum(1 for name in expected if name in used)
        key = key_map.get(category, category)
        coverage[key] = round(100.0 * completed / len(expected), 1)
    return coverage


def coverage_fields(coverage: Optional[Mapping[str, Any]]) -> Dict[str, float]:
    """Normalize a coverage mapping into ProjectStats field names."""
    source = coverage if isinstance(coverage, Mapping) else {}
    fields: Dict[str, float] = {}
    for stage in COVERAGE_STAGES:
        value = source.get(stage)
        if value is None:
            value = source.get(f"{stage}_coverage")
        if value is None and stage == "deps":
            value = source.get("dependency")
        fields[f"{stage}_coverage"] = max(0.0, min(100.0, _number(value)))
    return fields
