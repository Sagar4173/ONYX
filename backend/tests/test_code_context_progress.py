from tests.secret_fixtures import synthetic

from unittest.mock import AsyncMock, patch

import pytest

from services.scanning.scanners.real_scanner import RealSecurityScanner


def test_attach_code_context_scrubs_secrets_and_blocks_traversal(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text(
        synthetic(
            "def handler():\n",
            "    pass",
            "word = 'hunter2-",
            "secret'\n",
            "    return True\n",
        ),
        encoding="utf-8",
    )
    (tmp_path / "outside.py").write_text(
        synthetic("TOP_", "SEC", "RET = 'outside'", "\n"), encoding="utf-8"
    )
    findings = [
        {"file_path": "app.py", "line_number": 2},
        {"file_path": "../outside.py", "line_number": 1},
    ]

    RealSecurityScanner._attach_code_context(findings, str(repo))

    context = findings[0]["code_context"]
    assert context["start_line"] == 1
    assert context["end_line"] == 3
    rendered = "\n".join(line["text"] for line in context["lines"])
    assert "handler" in rendered
    assert "[REDACTED]" in rendered
    assert "hunter2-secret" not in rendered
    assert "code_context" not in findings[1]


@pytest.mark.asyncio
async def test_scan_repository_emits_real_progress_and_stage_coverage(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text(synthetic("sec", "ret = 'value'\n"), encoding="utf-8")
    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    events = []

    async def on_progress(event):
        events.append(event)

    def fail_secrets(_repo_path):
        scanner._mark_stage_failed("secrets")
        scanner._mark_tool_failed("detect-secrets")
        return []

    finding = {
        "title": "Hardcoded secret",
        "severity": "high",
        "scanner": "Custom-CodeQuality",
        "description": "Hardcoded value",
        "file_path": "app.py",
        "line_number": 1,
        "rule_id": "CUSTOM_SECRET",
        "code_snippet": "secret = '[REDACTED]'",
    }

    with (
        patch.object(
            scanner, "_clone_repository", AsyncMock(return_value=str(repo))
        ) as clone,
        patch.object(scanner, "_cleanup", AsyncMock()),
        patch.object(scanner, "_run_sast_scan", AsyncMock(return_value=[])),
        patch.object(scanner, "_run_code_quality_scan", AsyncMock(return_value=[finding])),
        patch.object(scanner, "_run_ai_app_scan", AsyncMock(return_value=[])),
        patch.object(
            scanner, "_run_secrets_scan", AsyncMock(side_effect=fail_secrets)
        ),
        patch.object(scanner, "_get_repo_metadata", AsyncMock(return_value={})),
        patch.object(scanner, "_count_files", return_value={".py": 1}),
    ):
        result = await scanner.scan_repository(
            "https://github.com/acme/demo.git",
            "main",
            scan_types=["sast", "secrets"],
            progress_callback=on_progress,
        )

    clone.assert_awaited_once()
    event_names = [event["event"] for event in events]
    assert event_names[0] == "clone_started"
    assert "clone_completed" in event_names
    assert "tool_completed" in event_names
    assert "tool_failed" in event_names
    failed_event = next(e for e in events if e["event"] == "tool_failed")
    assert failed_event["tool"] == "detect-secrets"
    metadata = result["scan_metadata"]
    assert metadata["tools_used"] == ["bandit", "custom", "ai-app"]
    assert metadata["failed_tools"] == ["detect-secrets"]
    assert metadata["stage_coverage"]["sast"] == 100.0
    assert metadata["stage_coverage"]["secrets"] == 0.0
    assert metadata["stage_coverage"]["deps"] == 0.0
    finding_result = result["detailed_findings"][0]
    assert finding_result["code_context"]["lines"][0]["number"] == 1
    assert "value" not in finding_result["code_context"]["lines"][0]["text"]


def test_finding_metadata_preserves_captured_code_context():
    from routes.webhook.scan_operations import _finding_metadata

    metadata = _finding_metadata(
        {
            "package_name": "django",
            "code_context": {
                "start_line": 1,
                "end_line": 1,
                "lines": [{"number": 1, "text": "x = 1"}],
            },
        }
    )
    assert metadata["package_name"] == "django"
    assert metadata["code_context"]["lines"][0]["text"] == "x = 1"
