"""Bounded report analytics aggregation helpers."""
from typing import Any, Dict, List, Optional

from models.report import ScanReport, ScanStatus


def _value(value: Any) -> Any:
    return value.value if hasattr(value, "value") else value


def report_analytics_pipeline(cutoff_date, extra_match: Optional[Dict[str, Any]] = None):
    match_conditions: List[Dict[str, Any]] = [{"created_at": {"$gte": cutoff_date}}]
    if extra_match:
        match_conditions.append(extra_match)
    return [
        {"$match": {"$and": match_conditions}},
        {
            "$project": {
                "_id": 0,
                "project_name": 1,
                "status": 1,
                "total_findings": 1,
                "findings_by_severity": 1,
                "scan_results": {
                    "$map": {
                        "input": {"$ifNull": ["$scan_results", []]},
                        "as": "sr",
                        "in": {
                            "scanner": "$$sr.scanner",
                            "status": "$$sr.status",
                            "duration_seconds": "$$sr.duration_seconds",
                            "findings_count": {
                                "$size": {"$ifNull": ["$$sr.findings", []]}
                            },
                        },
                    }
                },
            }
        },
    ]


async def load_projected_report_docs(
    cutoff_date, extra_match: Optional[Dict[str, Any]] = None
) -> List[Dict[str, Any]]:
    """Return report docs without raw findings payloads (server-side projection)."""
    collection = ScanReport.get_motor_collection()
    pipeline = report_analytics_pipeline(cutoff_date, extra_match=extra_match)
    docs = await collection.aggregate(pipeline).to_list(length=None)
    return list(docs)


def serialize_report_for_analytics(report) -> Dict[str, Any]:
    """Normalize an in-memory report or mocked object to the projected shape."""
    scan_results = []
    for result in getattr(report, "scan_results", None) or []:
        findings = getattr(result, "findings", None) or []
        if isinstance(result, dict):
            findings = result.get("findings") or []
            findings_count = result.get("findings_count")
            if findings_count is None:
                findings_count = len(findings)
            scan_results.append(
                {
                    "scanner": _value(result.get("scanner")),
                    "status": _value(result.get("status")),
                    "duration_seconds": result.get("duration_seconds"),
                    "findings_count": findings_count,
                }
            )
            continue
        scan_results.append(
            {
                "scanner": _value(getattr(result, "scanner", "")),
                "status": _value(getattr(result, "status", "")),
                "duration_seconds": getattr(result, "duration_seconds", None),
                "findings_count": len(findings),
            }
        )
    return {
        "project_name": getattr(report, "project_name", None)
        if not isinstance(report, dict)
        else report.get("project_name"),
        "status": _value(
            getattr(report, "status", None)
            if not isinstance(report, dict)
            else report.get("status")
        ),
        "total_findings": (
            getattr(report, "total_findings", 0)
            if not isinstance(report, dict)
            else report.get("total_findings", 0)
        )
        or 0,
        "findings_by_severity": (
            getattr(report, "findings_by_severity", {})
            if not isinstance(report, dict)
            else report.get("findings_by_severity", {})
        )
        or {},
        "scan_results": scan_results,
    }


def compute_analytics_metrics(docs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute shared scan, vulnerability, scanner, and project metrics."""
    completed = _value(ScanStatus.COMPLETED)
    partial = _value(ScanStatus.PARTIAL)
    failed = _value(ScanStatus.FAILED)

    total_scans = len(docs)
    completed_scans = sum(1 for d in docs if _value(d.get("status")) == completed)
    partial_scans = sum(1 for d in docs if _value(d.get("status")) == partial)
    failed_scans = sum(1 for d in docs if _value(d.get("status")) == failed)

    vulnerability_summary = {
        key: sum(
            int((d.get("findings_by_severity") or {}).get(key) or 0) for d in docs
        )
        for key in ("critical", "high", "medium", "low", "info")
    }

    scanner_performance: Dict[str, Dict[str, Any]] = {}
    for doc in docs:
        for result in doc.get("scan_results") or []:
            scanner = str(_value(result.get("scanner")) or "unknown")
            entry = scanner_performance.setdefault(
                scanner,
                {
                    "total_runs": 0,
                    "successful_runs": 0,
                    "total_findings": 0,
                    "avg_duration": 0,
                    "total_duration": 0,
                },
            )
            entry["total_runs"] += 1
            if _value(result.get("status")) == completed:
                entry["successful_runs"] += 1
                entry["total_findings"] += int(result.get("findings_count") or 0)
                duration = result.get("duration_seconds") or 0
                entry["total_duration"] += duration
    for stats in scanner_performance.values():
        if stats["successful_runs"] > 0:
            stats["avg_duration"] = stats["total_duration"] / stats["successful_runs"]
        stats.pop("total_duration", None)

    project_findings: Dict[str, Dict[str, Any]] = {}
    for doc in docs:
        project = doc.get("project_name") or "Unknown"
        entry = project_findings.setdefault(
            project,
            {
                "project_name": project,
                "total_findings": 0,
                "scans_count": 0,
                "critical_findings": 0,
                "high_findings": 0,
            },
        )
        entry["total_findings"] += int(doc.get("total_findings") or 0)
        entry["scans_count"] += 1
        severities = doc.get("findings_by_severity") or {}
        entry["critical_findings"] += int(severities.get("critical") or 0)
        entry["high_findings"] += int(severities.get("high") or 0)

    return {
        "total_scans": total_scans,
        "completed_scans": completed_scans,
        "partial_scans": partial_scans,
        "failed_scans": failed_scans,
        "vulnerability_summary": vulnerability_summary,
        "scanner_performance": scanner_performance,
        "project_findings": project_findings,
    }
