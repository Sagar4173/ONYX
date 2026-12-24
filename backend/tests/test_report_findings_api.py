from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models.report import (
    GitMetadata,
    ScanReport,
    ScanResult,
    ScanStatus,
    ScannerType,
    SeverityLevel,
    VulnerabilityFinding,
)
from routes.reports.detail import (
    get_finding_code,
    get_report,
    get_report_finding,
    list_report_findings,
)
from routes.reports.listing import _format_report_row, list_reports


def _finding(
    finding_id,
    title,
    severity,
    path,
    line,
    *,
    snippet="",
    metadata=None,
):
    return VulnerabilityFinding(
        id=finding_id,
        scanner=ScannerType.SEMGREP,
        rule_id=finding_id,
        title=title,
        description=f"{title} description",
        severity=severity,
        file_path=path,
        line_start=line,
        code_snippet=snippet,
        metadata=metadata or {},
    )


def _report():
    report = MagicMock()
    report.id = "report-1"
    report.project_id = "project-1"
    report.project_name = "demo"
    report.scan_id = "scan-1"
    report.user_id = "user-1"
    report.status = ScanStatus.COMPLETED
    now = datetime.now(timezone.utc)
    report.created_at = now
    report.started_at = now
    report.completed_at = now
    report.updated_at = now
    report.duration_seconds = 12.0
    report.git_metadata = GitMetadata(
        repository_url="https://github.com/acme/demo",
        branch="main",
        commit_hash="a" * 40,
        event_type="manual_scan",
    )
    report.scan_results = [
        ScanResult(
            scanner=ScannerType.SEMGREP,
            status=ScanStatus.COMPLETED,
            findings=[
                _finding(
                    "f-1",
                    "SQL Injection",
                    SeverityLevel.HIGH,
                    "app/db.py",
                    12,
                    snippet="cursor.execute(query)",
                    metadata={
                        "code_context": {
                            "start_line": 10,
                            "end_line": 14,
                            "language": "py",
                            "lines": [
                                {"number": 10, "text": "def handler(request):"},
                                {"number": 12, "text": "query = build(request)"},
                            ],
                        }
                    },
                ),
                _finding(
                    "f-2",
                    "Weak hash",
                    SeverityLevel.LOW,
                    "app/auth.py",
                    40,
                    snippet="hashlib.md5(data)",
                ),
                _finding(
                    "f-3",
                    "Path traversal",
                    SeverityLevel.HIGH,
                    "app/files.py",
                    7,
                ),
            ],
        ),
        ScanResult(
            scanner=ScannerType.GITLEAKS,
            status=ScanStatus.COMPLETED,
            findings=[
                _finding(
                    "f-4",
                    "Secret token",
                    SeverityLevel.HIGH,
                    ".env",
                    2,
                )
            ],
        ),
    ]
    report.total_findings = 4
    report.findings_by_severity = {
        "critical": 0,
        "high": 3,
        "medium": 0,
        "low": 1,
        "info": 0,
    }
    report.tags = ["demo"]
    report.metadata = {
        "findings": [{"id": f"f-{i}"} for i in range(1, 5)],
        "security_score": 40.0,
        "scan_types": ["sast", "secrets"],
        "failed_tools": [],
        "pending_fixes": {"f-1": "secret"},
    }
    report.ai_analysis = None
    report.scan_results[0].started_at = now
    report.scan_results[0].completed_at = now
    report.scan_results[0].duration_seconds = 5.0
    report.scan_results[0].summary = {"high": 2, "low": 1}
    report.scan_results[0].error_message = ""
    report.scan_results[1].started_at = now
    report.scan_results[1].completed_at = now
    report.scan_results[1].duration_seconds = 3.0
    report.scan_results[1].summary = {"high": 1}
    report.scan_results[1].error_message = ""
    return report


@pytest.mark.asyncio
async def test_report_detail_bounds_findings_and_strips_duplicate_metadata():
    report = _report()
    with patch(
        "routes.reports.detail._load_report_with_access",
        AsyncMock(return_value=report),
    ):
        data = await get_report(
            "report-1",
            findings_limit=1,
            findings_offset=0,
            severity=None,
            search=None,
            current_user=SimpleNamespace(id="user-1"),
        )

    findings = data["scan_results"][0]["findings"]
    assert len(findings) == 1
    assert findings[0]["id"] == "f-1"
    assert findings[0]["scanner"] == "semgrep"
    assert data["scan_results"][0]["findings_count"] == 3
    assert data["findings_pagination"] == {
        "total": 4,
        "offset": 0,
        "limit": 1,
        "has_more": True,
    }
    assert data["summary"]["total_findings"] == 4
    assert data["total_findings"] == 4
    assert data["findings_by_severity"]["high"] == 3
    assert data["security_score"] == 40.0
    assert findings[0]["source_url"] == (
        "https://github.com/acme/demo/blob/" + ("a" * 40) + "/app/db.py#L12"
    )
    assert "findings" not in data["metadata"]
    assert "pending_fixes" not in data["metadata"]


@pytest.mark.asyncio
async def test_findings_list_supports_pagination_severity_and_search():
    report = _report()
    with patch(
        "routes.reports.detail._load_report_with_access",
        AsyncMock(return_value=report),
    ):
        page = await list_report_findings(
            "report-1",
            limit=1,
            offset=1,
            severity=None,
            search=None,
            scanner=None,
            current_user=SimpleNamespace(id="user-1"),
        )
        filtered = await list_report_findings(
            "report-1",
            limit=10,
            offset=0,
            severity="high",
            search="secret",
            scanner=None,
            current_user=SimpleNamespace(id="user-1"),
        )

    assert page["total"] == 4
    assert page["has_more"] is True
    assert [f["id"] for f in page["findings"]] == ["f-2"]
    assert filtered["total"] == 1
    assert filtered["findings"][0]["id"] == "f-4"
    assert filtered["findings"][0]["scanner"] == "gitleaks"


@pytest.mark.asyncio
async def test_single_finding_and_code_context_endpoints():
    report = _report()
    with patch(
        "routes.reports.detail._load_report_with_access",
        AsyncMock(return_value=report),
    ):
        envelope = await get_report_finding(
            "report-1", "f-1", current_user=SimpleNamespace(id="user-1")
        )
        code = await get_finding_code(
            "report-1", "f-1", current_user=SimpleNamespace(id="user-1")
        )
        snippet_code = await get_finding_code(
            "report-1", "f-2", current_user=SimpleNamespace(id="user-1")
        )
        missing_code = await get_finding_code(
            "report-1", "f-3", current_user=SimpleNamespace(id="user-1")
        )
        with pytest.raises(Exception):
            await get_report_finding(
                "report-1", "missing", current_user=SimpleNamespace(id="user-1")
            )

    assert envelope["finding"]["id"] == "f-1"
    assert envelope["finding"]["code_context"]["lines"][0]["number"] == 10
    assert envelope["finding"]["source_url"].endswith("/app/db.py#L12")
    assert envelope["scan_id"] == "scan-1"
    assert envelope["project_id"] == "project-1"
    assert envelope["finding_ids"] == ["f-1", "f-2", "f-3", "f-4"]
    assert code["available"] is True
    assert code["source"] == "captured_context"
    assert code["file_path"] == "app/db.py"
    assert snippet_code["available"] is True
    assert snippet_code["source"] == "snippet"
    assert missing_code["available"] is False


def test_format_report_row_includes_security_score_and_scan_types():
    report = _report()
    row = _format_report_row(report)
    assert row["security_score"] == 40.0
    assert row["scan_types"] == ["sast", "secrets"]
    assert row["total_findings"] == 4
    assert row["branch"] == "main"


@pytest.mark.asyncio
async def test_list_reports_supports_page_search_and_sorting():
    report = _report()
    query = MagicMock()
    query.sort.return_value = query
    query.skip.return_value = query
    query.limit.return_value = query
    query.to_list = AsyncMock(return_value=[report])
    query.count = AsyncMock(return_value=25)

    with (
        patch(
            "routes.reports.listing.get_user_project_ids",
            AsyncMock(return_value=["project-1"]),
        ),
        patch("routes.reports.listing.ScanReport.find", return_value=query) as find,
    ):
        data = await list_reports(
            limit=50,
            skip=0,
            page=2,
            per_page=10,
            search="demo",
            sort_by="total_findings",
            sort_order="asc",
            project_id=None,
            project_name=None,
            status=None,
            branch=None,
            severity_filter=None,
            days_back=None,
            current_user=SimpleNamespace(id="user-1"),
        )

    assert data["pagination"] == {
        "total": 25,
        "skip": 10,
        "limit": 10,
        "has_more": True,
        "page": 2,
        "per_page": 10,
        "total_pages": 3,
    }
    assert data["reports"][0]["security_score"] == 40.0
    query.skip.assert_called_with(10)
    query.limit.assert_called_with(10)
    query.sort.assert_called_with(
        [("total_findings", 1), ("created_at", -1)]
    )
    filters = find.call_args.args[0]
    assert "$and" in filters
    search_clause = [c for c in filters["$and"] if "$or" in c][-1]
    assert search_clause["$or"][0]["project_name"]["$regex"] == "demo"
    assert search_clause["$or"][0]["project_name"]["$options"] == "i"
