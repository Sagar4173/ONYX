"""Deterministic scanner used for E2E and CI test runs.

The mock scanner returns a fixed set of findings without cloning a repository
or invoking external security tools. It is only selected when
``USE_MOCK_SCANNERS=true`` and the environment is not production.
"""

from typing import Any, Dict, List


class MockSecurityScanner:
    """In-memory scanner with a stable, reproducible result set."""

    async def scan_repository(
        self, repository_url: str, branch: str = "main"
    ) -> Dict[str, Any]:
        detailed_findings: List[Dict[str, Any]] = [
            {
                "scanner": "bandit",
                "rule_id": "E2E-CRITICAL-001",
                "title": "Mock command injection",
                "description": "Deterministic critical finding emitted by the E2E mock scanner.",
                "severity": "critical",
                "confidence": "high",
                "file_path": "app/main.py",
                "line_number": 42,
                "column_number": 5,
                "code_snippet": "os.system(user_input)",
                "owasp_category": "A03:2021 - Injection",
            },
            {
                "scanner": "detect-secrets",
                "rule_id": "E2E-HIGH-001",
                "title": "Mock hardcoded credential",
                "description": "Deterministic high finding emitted by the E2E mock scanner.",
                "severity": "high",
                "confidence": "medium",
                "file_path": "app/config.py",
                "line_number": 12,
                "column_number": 1,
                "code_snippet": "API_TOKEN = 'mock-token'",
                "owasp_category": "A07:2021 - Identification and Authentication Failures",
            },
            {
                "scanner": "safety",
                "rule_id": "E2E-LOW-001",
                "title": "Mock outdated dependency",
                "description": "Deterministic low finding emitted by the E2E mock scanner.",
                "severity": "low",
                "confidence": "high",
                "file_path": "requirements.txt",
                "line_number": 3,
                "column_number": 1,
                "code_snippet": "example-package==0.0.1",
                "owasp_category": "A06:2021 - Vulnerable and Outdated Components",
            },
        ]

        findings_by_severity = {
            "critical": 1,
            "high": 1,
            "medium": 0,
            "low": 1,
            "info": 0,
        }

        return {
            "total_findings": len(detailed_findings),
            "findings_by_severity": findings_by_severity,
            "detailed_findings": detailed_findings,
            "repository_metadata": {
                "commit_hash": "mock-e2e-commit",
                "commit_message": "Deterministic E2E scan fixture",
                "commit_author": "ONYX E2E",
            },
            "scan_metadata": {
                "scan_types": ["sast", "secrets", "sca"],
                "tools_used": ["mock-scanner"],
                "scanned_files": {"files_scanned": 3, "total_files": 3},
                "scan_completed": True,
            },
        }
