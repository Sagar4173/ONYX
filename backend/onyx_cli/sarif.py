"""SARIF 2.1.0 rendering for local ONYX scans."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from onyx_cli import __version__
from onyx_cli.scan_result import LocalScanResult
from onyx_cli.terminal import safe_text

_SARIF_LEVEL = {
    "critical": "error",
    "high": "error",
    "medium": "warning",
    "low": "note",
    "info": "note",
}


def _severity(finding: Dict[str, Any]) -> str:
    value = str(finding.get("severity") or "medium").strip().lower()
    return value if value in _SARIF_LEVEL else "medium"


def build_scan_sarif(
    result: LocalScanResult,
    *,
    error: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a SARIF 2.1.0 document for one local scan result."""
    rules: List[Dict[str, Any]] = []
    rule_index: Dict[str, int] = {}

    for finding in result.findings:
        rule_id = safe_text(
            finding.get("rule_id") or finding.get("title") or "unknown",
            limit=200,
        ) or "unknown"
        if rule_id in rule_index:
            continue
        rule_index[rule_id] = len(rules)
        severity = _severity(finding)
        rules.append(
            {
                "id": rule_id,
                "name": rule_id,
                "shortDescription": {
                    "text": safe_text(
                        finding.get("title") or rule_id, limit=300
                    )
                    or rule_id
                },
                "properties": {
                    "severity": severity,
                    "source": safe_text(
                        finding.get("source") or "", limit=80
                    ),
                },
            }
        )

    results: List[Dict[str, Any]] = []
    for finding in result.findings:
        rule_id = safe_text(
            finding.get("rule_id") or finding.get("title") or "unknown",
            limit=200,
        ) or "unknown"
        severity = _severity(finding)
        message = safe_text(
            finding.get("title")
            or finding.get("description")
            or rule_id,
            limit=1000,
        ) or rule_id
        entry: Dict[str, Any] = {
            "ruleId": rule_id,
            "ruleIndex": rule_index[rule_id],
            "level": _SARIF_LEVEL[severity],
            "message": {"text": message},
            "properties": {
                "severity": severity,
                "source": safe_text(
                    finding.get("source") or "", limit=80
                ),
            },
        }
        file_value = safe_text(
            finding.get("file") or "", limit=500
        ).replace("\\", "/")
        if file_value:
            physical: Dict[str, Any] = {
                "artifactLocation": {"uri": file_value}
            }
            try:
                line = int(finding.get("line") or 0)
            except (TypeError, ValueError):
                line = 0
            if line > 0:
                physical["region"] = {"startLine": line}
            entry["locations"] = [{"physicalLocation": physical}]
        results.append(entry)

    coverage = result.as_dict()["coverage"]
    invocation: Dict[str, Any] = {
        "executionSuccessful": (
            result.status != "error"
            and error is None
            and not result.scanner_errors
        ),
        "properties": {
            "status": result.status,
            "exitCode": result.exit_code,
            "profile": result.profile,
            "scanMode": getattr(result, "scan_mode", "repository"),
            "coverageComplete": bool(coverage.get("complete")),
        },
    }
    notifications: List[Dict[str, Any]] = []
    if error:
        notifications.append(
            {
                "level": "error",
                "message": {"text": safe_text(error, limit=1000)},
            }
        )
    for scanner_error in result.scanner_errors:
        notifications.append(
            {
                "level": "error",
                "message": {
                    "text": safe_text(scanner_error, limit=1000)
                },
            }
        )
    if notifications:
        invocation["toolExecutionNotifications"] = notifications

    onyx_properties: Dict[str, Any] = {
        "schemaVersion": 1,
        "status": result.status,
        "exitCode": result.exit_code,
        "profile": result.profile,
        "scanMode": getattr(result, "scan_mode", "repository"),
        "coverage": coverage,
    }
    if error:
        onyx_properties["error"] = safe_text(error, limit=1000)

    run = {
        "tool": {
            "driver": {
                "name": "ONYX CLI",
                "version": __version__,
                "informationUri": "https://github.com/Sagar4173/ONYX",
                "rules": rules,
            }
        },
        "results": results,
        "invocations": [invocation],
        "properties": {"onyx": onyx_properties},
    }
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [run],
    }
