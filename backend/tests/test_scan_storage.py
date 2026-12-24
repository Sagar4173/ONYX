"""Tests for bounded scan-finding persistence (MongoDB 16 MiB safety)."""
from datetime import datetime, timezone

import pytest

from models.report import (
    ScannerType,
    ScanResult,
    ScanStatus,
    SeverityLevel,
    VulnerabilityFinding,
)
from services.scanning.storage import (
    MAX_FINDINGS_PAYLOAD_BYTES,
    prepare_scan_results_for_storage,
)


def _finding(
    finding_id,
    *,
    severity=SeverityLevel.LOW,
    description="Finding description",
    metadata=None,
):
    return VulnerabilityFinding(
        id=finding_id,
        scanner=ScannerType.SEMGREP,
        rule_id=finding_id,
        title=f"Finding {finding_id}",
        description=description,
        severity=severity,
        confidence="HIGH",
        file_path="app/service.py",
        line_start=10,
        line_end=10,
        code_snippet="eval(user_input)",
        owasp_category="Security",
        metadata=metadata or {},
    )


def _result(findings, *, scanner=ScannerType.SEMGREP):
    now = datetime.now(timezone.utc)
    return ScanResult(
        scanner=scanner,
        status=ScanStatus.COMPLETED,
        started_at=now,
        completed_at=now,
        duration_seconds=1.5,
        findings=list(findings),
        summary={
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
        },
    )


def _context(size=2000):
    return {
        "start_line": 8,
        "end_line": 10,
        "language": "py",
        "lines": [
            {"number": 8, "text": "def handler(request):"},
            {"number": 9, "text": "x" * size},
            {"number": 10, "text": "return eval(request)"},
        ],
    }


def test_prepare_keeps_all_findings_and_compacts_fix_metadata():
    findings = [
        _finding(
            "R1",
            severity=SeverityLevel.HIGH,
            metadata={
                "code_context": _context(100),
                "package_name": "django",
                "vulnerable_spec": "<4.2.14",
                "cve_id": "CVE-2024-1",
            },
        ),
        _finding("R2", severity=SeverityLevel.LOW),
    ]
    prepared = prepare_scan_results_for_storage([_result(findings)])

    assert prepared.truncated is False
    assert prepared.stored_findings == 2
    assert prepared.total_findings == 2
    assert prepared.payload_bytes <= MAX_FINDINGS_PAYLOAD_BYTES

    stored_findings = prepared.scan_results[0]["findings"]
    assert [entry["id"] for entry in stored_findings] == ["R1", "R2"]
    assert stored_findings[0]["metadata"]["code_context"]["lines"][0][
        "number"
    ] == 8
    # Empty/default fields are omitted from persistence.
    assert "compliance_mappings" not in stored_findings[0]
    assert "threat_analysis" not in stored_findings[0]

    assert len(prepared.fix_metadata) == 2
    first_fix = prepared.fix_metadata[0]
    assert first_fix == {
        "rule_id": "R1",
        "file_path": "app/service.py",
        "scanner": "semgrep",
        "package_name": "django",
        "vulnerable_spec": "<4.2.14",
        "cve_id": "CVE-2024-1",
    }
    assert "code_context" not in first_fix
    assert "description" not in first_fix


def test_prepare_drops_code_context_when_payload_exceeds_budget():
    findings = [
        _finding(
            f"F{index}",
            severity=SeverityLevel.LOW,
            metadata={"code_context": _context(4000)},
        )
        for index in range(10)
    ]
    full = prepare_scan_results_for_storage([_result(findings)])
    budget = max(512, full.payload_bytes // 2)

    prepared = prepare_scan_results_for_storage([_result(findings)], max_bytes=budget)

    assert prepared.payload_bytes <= budget
    assert prepared.truncated is False
    assert prepared.stored_findings == 10
    stored_findings = prepared.scan_results[0]["findings"]
    assert len(stored_findings) == 10
    contexts_present = sum(
        1
        for entry in stored_findings
        if isinstance(entry.get("metadata", {}).get("code_context"), dict)
    )
    assert contexts_present < 10


def test_prepare_prioritizes_high_severity_and_truncates_when_needed():
    findings = [
        _finding(
            f"L{index}",
            severity=SeverityLevel.LOW,
            description="l" * 600,
            metadata={"code_context": _context(600)},
        )
        for index in range(30)
    ]
    findings.append(
        _finding(
            "CRIT",
            severity=SeverityLevel.CRITICAL,
            description="Critical issue",
        )
    )
    prepared = prepare_scan_results_for_storage(
        [_result(findings)], max_bytes=6000
    )

    assert prepared.truncated is True
    assert 1 <= prepared.stored_findings < prepared.total_findings
    assert prepared.total_findings == 31
    assert prepared.payload_bytes <= 6000
    kept_ids = {
        entry["id"]
        for result in prepared.scan_results
        for entry in result["findings"]
    }
    assert "CRIT" in kept_ids
    assert len(prepared.fix_metadata) == prepared.stored_findings


def test_prepare_handles_empty_results():
    prepared = prepare_scan_results_for_storage([_result([])])

    assert prepared.scan_results == [
        {
            key: value
            for key, value in prepared.scan_results[0].items()
            if key != "findings"
        }
        | {"findings": []}
    ]
    assert prepared.stored_findings == 0
    assert prepared.total_findings == 0
    assert prepared.fix_metadata == []
    assert prepared.truncated is False


@pytest.mark.asyncio
async def test_process_real_scan_splits_finding_storage_and_compacts_metadata(
    monkeypatch,
):
    from tests.test_scan_progress_state import (
        _run_process_real_scan,
        _scan_metadata,
        _ScriptedScanner,
    )

    detailed_findings = [
        {
            "scanner": "semgrep",
            "rule_id": "R1",
            "title": "SQL injection",
            "description": "Unsanitized query",
            "severity": "high",
            "confidence": "HIGH",
            "file_path": "app/db.py",
            "line_number": 12,
            "column_number": 2,
            "code_snippet": "cursor.execute(query)",
            "owasp_category": "A03: Injection",
            "code_context": _context(50),
        },
        {
            "scanner": "safety",
            "rule_id": "VULN_DEP_1",
            "title": "Vulnerable dependency",
            "description": "django issue",
            "severity": "medium",
            "confidence": "HIGH",
            "file_path": "requirements.txt",
            "line_number": 1,
            "column_number": 0,
            "code_snippet": "",
            "owasp_category": "Security",
            "package_name": "django",
            "vulnerable_spec": "<4.2.14",
            "cve_id": "CVE-2024-1",
            "code_context": _context(50),
        },
    ]
    result_payload = {
        "total_findings": 2,
        "findings_by_severity": {
            "critical": 0,
            "high": 1,
            "medium": 1,
            "low": 0,
            "info": 0,
        },
        "detailed_findings": detailed_findings,
        "repository_metadata": {},
        "scan_metadata": _scan_metadata(
            ["sast"], failed_tools=[], tools_used=["semgrep", "safety"]
        ),
    }
    scanner = _ScriptedScanner([], result=result_payload)

    result, updates, _ws = await _run_process_real_scan(
        monkeypatch, "scan-storage-1", scanner
    )

    assert result == "completed"
    sets = [
        update["$set"]
        for update in updates
        if isinstance(update, dict) and isinstance(update.get("$set"), dict)
    ]
    results_updates = [entry for entry in sets if "scan_results" in entry]
    metadata_updates = [
        entry for entry in sets if "metadata.findings" in entry
    ]
    assert len(results_updates) == 1
    assert len(metadata_updates) == 1
    # The findings payload and the rest of the report must not share one
    # MongoDB update command document.
    assert "metadata.findings" not in results_updates[0]
    assert "scan_results" not in metadata_updates[0]

    stored_results = results_updates[0]["scan_results"]
    assert sum(len(item["findings"]) for item in stored_results) == 2
    semgrep = next(
        item for item in stored_results if item["scanner"] == "semgrep"
    )
    assert semgrep["findings"][0]["metadata"]["code_context"]["lines"][0][
        "number"
    ] == 8
    safety = next(
        item for item in stored_results if item["scanner"] == "safety"
    )
    assert safety["findings"][0]["metadata"]["package_name"] == "django"

    fix_entries = metadata_updates[0]["metadata.findings"]
    assert len(fix_entries) == 2
    assert all("code_context" not in entry for entry in fix_entries)
    assert all("description" not in entry for entry in fix_entries)
    assert {entry["rule_id"] for entry in fix_entries} == {
        "R1",
        "VULN_DEP_1",
    }
    assert metadata_updates[0]["metadata.findings_truncated"] is False
    assert metadata_updates[0]["metadata.stored_findings"] == 2
