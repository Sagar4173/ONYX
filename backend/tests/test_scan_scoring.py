from datetime import datetime, timezone

import pytest

from models.project import Project, RepositoryConfig
from utils.scan_scoring import (
    calculate_compliance_score,
    calculate_security_score,
    calculate_stage_coverage,
    coverage_fields,
    report_security_score,
)


def test_security_and_compliance_scores_use_shared_weights():
    severities = {"critical": 1, "high": 2, "medium": 3, "low": 1, "info": 4}
    assert calculate_security_score(severities) == 58.5
    assert calculate_compliance_score(severities) == 71.4
    assert calculate_security_score({"critical": 10}) == 28.6
    assert calculate_security_score({"critical": 0, "high": 5, "medium": 37, "low": 0}) == 27.8


def test_report_security_score_prefers_metadata_and_falls_back_to_severities():
    assert report_security_score({"metadata": {"security_score": 72.5}}) == 72.5
    assert report_security_score(
        {
            "metadata": {"security_score": 0},
            "findings_by_severity": {
                "critical": 0,
                "high": 5,
                "medium": 37,
                "low": 0,
            },
        }
    ) == 27.8
    assert (
        report_security_score(
            {
                "metadata": {},
                "findings_by_severity": {"critical": 0, "high": 2, "medium": 0, "low": 0},
            }
        )
        == 76.9
    )
    assert report_security_score({"metadata": {}}) is None


def test_stage_coverage_counts_only_completed_tools_for_selected_stages():
    coverage = calculate_stage_coverage(
        ["sast", "secrets", "dependency"],
        tools_used=["bandit", "custom", "ai-app"],
        failed_tools=["detect-secrets", "safety"],
    )
    assert coverage == {
        "sast": 100.0,
        "secrets": 0.0,
        "deps": 0.0,
        "container": 0.0,
        "iac": 0.0,
        "dast": 0.0,
    }
    partial = calculate_stage_coverage(
        ["sast"], tools_used=["custom", "ai-app"], failed_tools=["bandit"]
    )
    assert partial["sast"] == pytest.approx(66.7)
    assert partial["deps"] == 0.0


def test_coverage_fields_accept_legacy_dependency_key():
    fields = coverage_fields(
        {"sast": 100, "secrets": 50, "dependency": 100, "dast": 25}
    )
    assert fields == {
        "sast_coverage": 100.0,
        "secrets_coverage": 50.0,
        "deps_coverage": 100.0,
        "container_coverage": 0.0,
        "iac_coverage": 0.0,
        "dast_coverage": 25.0,
    }


def test_project_update_stats_persists_coverage_and_latest_scan_identity():
    project = Project.model_construct(
        name="demo",
        repository=RepositoryConfig(url="https://github.com/acme/demo"),
        owner_id="user-1",
        created_by="user-1",
    )
    project.update_stats(
        {
            "severity_distribution": {
                "critical": 1,
                "high": 2,
                "medium": 0,
                "low": 1,
                "info": 0,
            },
            "security_score": 50.0,
            "compliance_score": 70.0,
            "coverage": {
                "sast": 100.0,
                "secrets": 100.0,
                "deps": 0.0,
                "container": 0.0,
                "iac": 0.0,
                "dast": 0.0,
            },
            "scan_id": "scan-1",
            "scan_status": "partial",
        }
    )
    assert project.stats.total_scans == 1
    assert project.stats.critical_vulnerabilities == 1
    assert project.stats.high_vulnerabilities == 2
    assert project.stats.low_vulnerabilities == 1
    assert project.stats.security_score == 50.0
    assert project.stats.compliance_score == 70.0
    assert project.stats.sast_coverage == 100.0
    assert project.stats.secrets_coverage == 100.0
    assert project.stats.deps_coverage == 0.0
    assert project.stats.last_scan_id == "scan-1"
    assert project.stats.last_scan_status == "partial"
    assert isinstance(project.stats.last_updated, datetime)
    assert project.stats.last_updated.tzinfo is not None
