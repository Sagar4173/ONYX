"""Secret findings must keep a stable per-secret identity and readable type."""

import json
import subprocess
from pathlib import Path

import pytest

from routes.webhook.scan_operations import _finding_metadata
from services.scanning.scanners.real_scanner import RealSecurityScanner


def test_finding_metadata_preserves_secret_identity_without_raw_value():
    metadata = _finding_metadata(
        {
            "hashed_secret": "abc123hash",
            "secret_type": "AWS Access Key",
            "is_secret": False,
            "is_verified": True,
            "Secret": "AKIAIOSFODNN7EXAMPLE",
            "package_name": "requests",
        }
    )

    assert metadata == {
        "hashed_secret": "abc123hash",
        "secret_type": "AWS Access Key",
        "is_secret": False,
        "is_verified": True,
        "package_name": "requests",
    }
    assert "AKIAIOSFODNN7EXAMPLE" not in str(metadata)


@pytest.mark.asyncio
async def test_real_scanner_keeps_detect_secrets_identity(tmp_path: Path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "config.py").write_text('token = "example"\n', encoding="utf-8")

    payload = {
        "version": "1.5.0",
        "results": {
            str(repo / "config.py"): [
                {
                    "type": "AWS Access Key",
                    "line_number": 3,
                    "hashed_secret": "feedface1234",
                    "is_secret": True,
                    "is_verified": False,
                }
            ]
        },
    }

    def fake_run(cmd, *args, **kwargs):
        if "--version" in cmd:
            return subprocess.CompletedProcess(cmd, 0, "1.5.0", "")
        return subprocess.CompletedProcess(cmd, 0, json.dumps(payload), "")

    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    monkeypatch.setattr(
        "services.scanning.scanners.real_scanner.subprocess.run",
        fake_run,
    )
    findings = await scanner._run_secrets_scan(str(repo))

    assert len(findings) == 1
    finding = findings[0]
    assert finding["secret_type"] == "AWS Access Key"
    assert finding["hashed_secret"] == "feedface1234"
    assert finding["is_secret"] is True
    assert finding["is_verified"] is False
    assert "example" not in finding.values()
    assert scanner.failed_stages == []


@pytest.mark.asyncio
async def test_real_scanner_marks_failed_secrets_stage(tmp_path: Path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "config.py").write_text('token = "example"\n', encoding="utf-8")

    def fake_run(cmd, *args, **kwargs):
        if "--version" in cmd:
            return subprocess.CompletedProcess(cmd, 0, "1.5.0", "")
        return subprocess.CompletedProcess(cmd, 1, "", "boom")

    scanner = RealSecurityScanner(temp_dir=str(tmp_path))
    monkeypatch.setattr(
        "services.scanning.scanners.real_scanner.subprocess.run",
        fake_run,
    )
    findings = await scanner._run_secrets_scan(str(repo))

    assert findings == []
    assert scanner.failed_stages == ["secrets"]
