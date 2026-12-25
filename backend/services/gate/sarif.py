"""SARIF 2.1.0 document builder for completed gate runs."""
from __future__ import annotations

import hashlib
import logging
from typing import Any, Dict, List, Optional

from models.base import SeverityLevel
from models.gate import GateDecision, GateRun, GateStatus

logger = logging.getLogger(__name__)

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
SARIF_VERSION = "2.1.0"
MAX_TEXT_CHARS = 1_000


def _text(value: str, limit: int = MAX_TEXT_CHARS) -> str:
    text = "".join(
        char for char in (value or "") if char in "\n\t" or ord(char) >= 32
    )
    return text.strip()[:limit]


def _severity(finding) -> SeverityLevel:
    try:
        return SeverityLevel(finding.severity)
    except ValueError:
        return SeverityLevel.INFO


def _level(severity: SeverityLevel) -> str:
    if severity in (SeverityLevel.CRITICAL, SeverityLevel.HIGH):
        return "error"
    if severity == SeverityLevel.MEDIUM:
        return "warning"
    return "note"


def _normalized_path(path: str) -> Optional[str]:
    """Return a safe relative SARIF URI, or None when the path is unsafe."""
    value = (path or "").strip().replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    if not value or value.startswith("/"):
        return None
    if len(value) > 1 and value[1] == ":":
        return None
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    return value


def _fingerprint(rule_id: str, path: str) -> str:
    value = f"{rule_id}\0{path}".encode("utf-8")
    return hashlib.sha256(value).hexdigest()


def _rule_for(finding) -> Dict[str, Any]:
    rule_id = _text(finding.rule_id or "unknown") or "unknown"
    title = _text(finding.title or rule_id)
    description = _text(finding.description or finding.title or rule_id)
    return {
        "id": rule_id,
        "name": rule_id,
        "shortDescription": {"text": title},
        "fullDescription": {"text": description},
        "properties": {"tags": ["security"]},
    }


def build_sarif_document(run: GateRun) -> Dict[str, Any]:
    """Build a SARIF 2.1.0 document from a terminal gate run."""
    rules: List[Dict[str, Any]] = []
    rule_indexes: Dict[str, int] = {}
    results: List[Dict[str, Any]] = []

    for finding in run.new_findings:
        path = _normalized_path(finding.file)
        if path is None:
            logger.warning(
                "Skipping SARIF result with unsafe path: gate_id=%s", run.gate_id
            )
            continue

        rule_id = _text(finding.rule_id or "unknown") or "unknown"
        if rule_id not in rule_indexes:
            rule_indexes[rule_id] = len(rules)
            rules.append(_rule_for(finding))

        title = _text(finding.title)
        message = f"{rule_id}: {title}" if title else rule_id
        results.append(
            {
                "ruleId": rule_id,
                "ruleIndex": rule_indexes[rule_id],
                "level": _level(_severity(finding)),
                "message": {"text": _text(message)},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": path},
                            "region": {
                                "startLine": max(int(finding.line or 0), 1)
                            },
                        }
                    }
                ],
                "partialFingerprints": {
                    "onyxFinding/v1": _fingerprint(rule_id, path)
                },
            }
        )

    notifications = [
        {
            "level": "warning",
            "message": {"text": _text(error)},
        }
        for error in run.scanner_errors
    ]

    return {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "ONYX",
                        "rules": rules,
                    }
                },
                "automationDetails": {"id": run.gate_id},
                "invocations": [
                    {
                        "executionSuccessful": not (
                            run.status == GateStatus.ERROR
                            or run.decision == GateDecision.ERROR
                        ),
                        "toolExecutionNotifications": notifications,
                    }
                ],
                "results": results,
            }
        ],
    }
