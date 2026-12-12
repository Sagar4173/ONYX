"""Integration tests for the deterministic AI application scanner."""

import pytest

from models.base import ScannerType, ScanType
from services.scanning.engine.orchestrator import ScanOrchestrator
from services.scanning.scanners.ai_app_scanner import AIAppScanner
from services.scanning.scanners.real_scanner import RealSecurityScanner


def test_ai_app_scanner_type_enum_value():
    assert ScannerType.AI_APP.value == "ai-app"


def test_orchestrator_registers_ai_app_scanner():
    scanners = ScanOrchestrator()._get_scanners_for_types([ScanType.SAST])

    assert any(isinstance(scanner, AIAppScanner) for scanner in scanners)


def test_scan_operations_maps_ai_app_and_raw_labels():
    from routes.webhook.scan_operations import _scanner_type_for_name

    assert _scanner_type_for_name("ai-app") == ScannerType.AI_APP
    assert _scanner_type_for_name("Bandit-SAST") == ScannerType.SEMGREP
    assert _scanner_type_for_name("Safety-SCA") == ScannerType.SAFETY
    assert _scanner_type_for_name("detect-secrets") == ScannerType.GITLEAKS
    assert _scanner_type_for_name("unrecognized") == ScannerType.GITLEAKS


@pytest.mark.asyncio
async def test_real_scanner_collects_ai_app_findings(tmp_path):
    (tmp_path / "app.py").write_text(
        "def run(response):\n    return eval(response)\n",
        encoding="utf-8",
    )

    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    findings = await scanner._run_ai_app_scan(str(tmp_path))

    assert [(finding["scanner"], finding["rule_id"]) for finding in findings] == [
        ("ai-app", "AI-LLM02-UNSAFE-OUTPUT")
    ]
    finding = findings[0]
    assert finding["severity"] == "high"
    assert finding["file_path"] == "app.py"
    assert finding["line_number"] == 2
    assert finding["owasp_category"] == "LLM02"
