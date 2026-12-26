"""Deterministic scanner used for E2E and CI test runs.

The mock scanner returns a fixed set of findings without cloning a repository
or invoking external security tools. It is only selected when
``USE_MOCK_SCANNERS=true`` and the environment is not production.
"""

from typing import Any, Dict, List, Optional

from utils.dast_targets import (
    normalize_dast_target_url,
    require_dast_authorization,
)
from utils.scan_selection import (
    DAST_SCANNER_NAMES,
    ScanMode,
    has_canonical_scanner_selection,
    resolve_canonical_scanner_selection,
    resolve_repository_scan_types,
)

_STAGE_BY_SCANNER = {
    "bandit": "sast",
    "detect-secrets": "secrets",
    "safety": "dependency",
}


class MockSecurityScanner:
    """In-memory scanner with a stable, reproducible result set."""

    async def scan_live(
        self,
        target_url: str,
        scan_types: Optional[List[str]] = None,
        dast_authorized: bool = False,
        progress_callback=None,
    ) -> Dict[str, Any]:
        require_dast_authorization(dast_authorized)
        target = normalize_dast_target_url(target_url)
        requested_types = list(scan_types or list(DAST_SCANNER_NAMES))
        selected, unsupported = resolve_canonical_scanner_selection(
            requested_types
        )
        if (
            unsupported
            or not selected
            or any(name not in DAST_SCANNER_NAMES for name in selected)
        ):
            raise ValueError(
                "Live Application Scan supports only DAST scanners "
                "(Nuclei, ZAP)."
            )
        return {
            "total_findings": 0,
            "findings_by_severity": {
                "critical": 0,
                "high": 0,
                "medium": 0,
                "low": 0,
                "info": 0,
            },
            "detailed_findings": [],
            "repository_metadata": {},
            "scan_metadata": {
                "scan_types": ["dast"],
                "requested_scan_types": requested_types,
                "unsupported_scan_types": [],
                "tools_used": list(selected),
                "failed_stages": [],
                "failed_tools": [],
                "stage_coverage": {
                    "sast": 0.0,
                    "secrets": 0.0,
                    "deps": 0.0,
                    "container": 0.0,
                    "iac": 0.0,
                    "dast": 100.0,
                },
                "scanned_files": {},
                "scan_completed": True,
                "scan_mode": ScanMode.LIVE.value,
                "scan_target_url": target,
            },
        }

    async def scan_repository(
        self,
        repository_url: str,
        branch: str = "main",
        scan_types: Optional[List[str]] = None,
        access_token: Optional[str] = None,
        progress_callback=None,
        dast_target_url: Optional[str] = None,
        host_audit_enabled: bool = False,
        dast_authorized: bool = False,
    ) -> Dict[str, Any]:
        requested_types, selected_types, unsupported_types = (
            resolve_repository_scan_types(scan_types)
        )
        if not selected_types:
            requested_label = ", ".join(unsupported_types or requested_types)
            raise ValueError(
                "Requested scan types are not supported by the repository "
                f"scanner: {requested_label}"
            )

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

        requested_types = [
            str(getattr(raw, "value", raw)).strip().lower()
            for raw in (scan_types or [])
            if str(getattr(raw, "value", raw)).strip()
        ]
        if has_canonical_scanner_selection(requested_types):
            from utils.dast_targets import normalize_dast_target_url
            from utils.scan_scoring import calculate_scanner_coverage, scanner_categories
            from utils.scan_selection import (
                DAST_SCANNER_NAMES,
                HOST_AUDIT_SCANNER_NAMES,
                resolve_canonical_scanner_selection,
            )

            selected_canonical, _unsupported = resolve_canonical_scanner_selection(
                requested_types
            )
            selected_names = set(selected_canonical)
            if any(name in DAST_SCANNER_NAMES for name in selected_names):
                if not dast_target_url:
                    raise ValueError(
                        "DAST scanners (Nuclei, ZAP) require a target URL."
                    )
                normalize_dast_target_url(dast_target_url)
                require_dast_authorization(dast_authorized)
            elif dast_target_url:
                normalize_dast_target_url(dast_target_url)
            if any(name in HOST_AUDIT_SCANNER_NAMES for name in selected_names):
                if not host_audit_enabled:
                    raise ValueError(
                        "Lynis requires explicit host audit opt-in."
                    )
            detailed_findings = [
                finding
                for finding in detailed_findings
                if str(finding.get("scanner", "")).strip().lower() in selected_names
            ]
            selected_types = scanner_categories(selected_canonical)
            tools_used = list(selected_canonical)
            stage_coverage = calculate_scanner_coverage(
                selected_canonical, selected_canonical, []
            )
        else:
            detailed_findings = [
                finding
                for finding in detailed_findings
                if _STAGE_BY_SCANNER[finding["scanner"]] in selected_types
            ]
            tools_used = ["mock-scanner"]
            stage_coverage = {
                "sast": 100.0 if "sast" in selected_types else 0.0,
                "secrets": 100.0 if "secrets" in selected_types else 0.0,
                "deps": 100.0 if "dependency" in selected_types else 0.0,
                "container": 0.0,
                "iac": 0.0,
                "dast": 0.0,
            }
        findings_by_severity = {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
        }
        for finding in detailed_findings:
            findings_by_severity[finding["severity"]] += 1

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
                "scan_types": selected_types,
                "requested_scan_types": requested_types or selected_types,
                "unsupported_scan_types": unsupported_types,
                "tools_used": tools_used,
                "failed_stages": [],
                "failed_tools": [],
                "stage_coverage": stage_coverage,
                "scanned_files": {"files_scanned": 3, "total_files": 3},
                "scan_completed": True,
            },
        }
