import json
import sqlite3
from datetime import datetime, timedelta, timezone

from models.base import ComplianceFramework, ThreatSeverity, VulnerabilityStatus
from services.scanning.vulnerability.manager import VulnerabilityManager
from services.security.security_metrics import SecurityMetricsEngine
from services.security.threat_intelligence import ThreatIntelligenceEngine


def _iso(value):
    return value.isoformat()


def test_vulnerability_filters_are_parameterized(tmp_path):
    manager = VulnerabilityManager(data_dir=str(tmp_path / "vulns"))
    now = datetime.now(timezone.utc)
    due = now - timedelta(days=1)
    with sqlite3.connect(manager.vuln_db_path) as conn:
        conn.execute(
            "INSERT INTO vulnerabilities ("
            "vuln_id, cve_id, title, description, severity, priority, status, "
            "asset_id, affected_component, location, cvss_score, epss_score, "
            "exposure_score, business_impact_score, risk_score, discovered_date, "
            "first_seen_date, assigned_date, due_date, resolved_date, verified_date, "
            "assigned_to, assignee_team, reporter, scanner_source, evidence, "
            "proof_of_concept, remediation_guidance, vendor_advisory, "
            "false_positive_reason, acceptance_justification, retest_count, "
            "escalation_level, tags, comments, created_at, updated_at"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "vuln-1", None, "SQL injection", "demo", "high", "high", "open",
                "asset-1", "app", "app.py", 7.5, 0.1, 1.0, 1.0, 50.0,
                _iso(now), _iso(now), None, _iso(due), None, None,
                "alice", None, None, "semgrep", "{}", None, "", None,
                None, None, 0, 0, "[]", "[]", _iso(now), _iso(now),
            ),
        )

    import asyncio

    async def run():
        both = await manager.get_vulnerabilities(
            status=VulnerabilityStatus.OPEN, asset_id="asset-1"
        )
        assert [item.vuln_id for item in both] == ["vuln-1"]
        assert await manager.get_vulnerabilities(asset_id="x' OR '1'='1") == []
        overdue = await manager.get_vulnerabilities(overdue_only=True)
        assert [item.vuln_id for item in overdue] == ["vuln-1"]
        assert await manager.get_vulnerabilities() != []

    asyncio.run(run())


def test_cve_filters_are_parameterized(tmp_path):
    engine = ThreatIntelligenceEngine(data_dir=str(tmp_path / "threats"))
    now = _iso(datetime.now(timezone.utc))
    with sqlite3.connect(engine.cve_db_path) as conn:
        conn.execute(
            "INSERT INTO cves ("
            "cve_id, description, severity, cvss_score, cvss_vector, "
            "published_date, modified_date, affected_products, reference_urls, "
            "cwe_ids, epss_score, kev_listed, exploit_available, vendor_advisories"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "CVE-2026-0001", "Example SQL injection issue", "high", 9.8,
                "CVSS:3.1/AV:N", now, now, json.dumps(["demo"]), "[]",
                json.dumps(["CWE-89"]), 0.5, 1, 0, "[]",
            ),
        )

    import asyncio

    async def run():
        assert [c.cve_id for c in await engine.search_cves(query="SQL")] == [
            "CVE-2026-0001"
        ]
        assert [
            c.cve_id
            for c in await engine.search_cves(
                severity=ThreatSeverity.HIGH, min_score=9.0, kev_only=True
            )
        ] == ["CVE-2026-0001"]
        assert await engine.search_cves(max_score=5.0) == []
        assert await engine.search_cves(query="%' OR 1=1 --") == []
        assert len(await engine.search_cves()) == 1

    asyncio.run(run())


def test_compliance_framework_filter_is_parameterized(tmp_path):
    engine = SecurityMetricsEngine(data_dir=str(tmp_path / "metrics"))
    now = _iso(datetime.now(timezone.utc))
    with sqlite3.connect(engine.compliance_db_path) as conn:
        conn.execute(
            "INSERT INTO compliance_assessments ("
            "framework, assessment_date, total_controls, passed_controls, "
            "failed_controls, not_applicable_controls, pass_percentage, score, "
            "status, findings, gaps, assessor, metadata"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "gdpr", now, 10, 8, 2, 0, 80.0, 80.0, "partial",
                "[]", "[]", "tester", json.dumps({"next_assessment": None}),
            ),
        )

    import asyncio

    async def run():
        all_results = await engine.get_compliance_results()
        assert [r.framework for r in all_results] == [ComplianceFramework.GDPR]
        filtered = await engine.get_compliance_results(ComplianceFramework.GDPR)
        assert [r.framework for r in filtered] == [ComplianceFramework.GDPR]
        assert await engine.get_compliance_results(ComplianceFramework.SOX) == []

    asyncio.run(run())
