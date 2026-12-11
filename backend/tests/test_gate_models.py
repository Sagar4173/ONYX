"""Tests for gate request/response models and the GateRun document."""
import pytest
from pydantic import ValidationError

from models.base import SeverityLevel
from models.gate import (
    GateDecision,
    GateFinding,
    GatePolicy,
    GateRequest,
    GateRun,
    GateStatus,
)

SHA_A = "a" * 40
SHA_B = "b" * 40


def _request(**overrides):
    values = {
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
    }
    values.update(overrides)
    return GateRequest(**values)


class TestGateRequest:
    def test_accepts_a_valid_request(self):
        request = _request()
        assert request.base_sha == SHA_A
        assert request.force is False
        assert request.policy.fail_on_new == [SeverityLevel.CRITICAL, SeverityLevel.HIGH]

    def test_rejects_short_sha(self):
        with pytest.raises(ValidationError, match="40-character"):
            _request(base_sha="abc")

    def test_rejects_uppercase_sha(self):
        with pytest.raises(ValidationError, match="lowercase"):
            _request(head_sha=SHA_B.upper())

    def test_rejects_non_hex_sha(self):
        with pytest.raises(ValidationError):
            _request(head_sha="z" * 40)

    def test_rejects_embedded_credentials(self):
        with pytest.raises(ValidationError, match="must not embed credentials"):
            _request(repository_url="https://ghp_secret@github.com/acme/app")

    def test_rejects_identical_base_and_head(self):
        with pytest.raises(ValidationError, match="must be different"):
            _request(base_sha=SHA_A, head_sha=SHA_A)

    def test_rejects_blank_repository(self):
        with pytest.raises(ValidationError):
            _request(repository_url="   ")

    def test_policy_dedupes_severities(self):
        policy = GatePolicy(
            fail_on_new=[SeverityLevel.HIGH, SeverityLevel.HIGH, SeverityLevel.CRITICAL]
        )
        assert policy.fail_on_new == [SeverityLevel.HIGH, SeverityLevel.CRITICAL]


class TestGateRun:
    def _run(self, **overrides):
        values = {
            "gate_id": "gate-1",
            "project_id": "project-1",
            "repository_url": "https://github.com/acme/app",
            "base_sha": SHA_A,
            "head_sha": SHA_B,
            "policy_hash": "policy-hash",
            "idempotency_key": "key",
            "created_by": "user-1",
        }
        values.update(overrides)
        # Beanie 1.30 needs an initialized collection for normal construction;
        # these tests only exercise field defaults and response mapping.
        return GateRun.model_construct(**values)

    def test_defaults_are_queued(self):
        run = self._run()
        assert run.status == GateStatus.QUEUED
        assert run.decision is None
        assert run.new_findings == []

    def test_response_counts_new_findings_by_severity(self):
        run = self._run(
            new_findings=[
                GateFinding(
                    rule_id="r1", title="Critical", description="d",
                    severity=SeverityLevel.CRITICAL, source="semgrep",
                    file="a.py", line=10,
                ),
                GateFinding(
                    rule_id="r2", title="Low", description="d",
                    severity=SeverityLevel.LOW, source="bandit",
                    file="b.py", line=20,
                ),
            ],
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            reason="New blocking findings: 1 critical",
            changed_files_count=3,
            base_findings_count=7,
            head_findings_count=9,
            ignored_findings_count=8,
        )
        response = run.to_response(reused=True)
        assert response.reused is True
        assert response.summary.new_total == 2
        assert response.summary.new_by_severity["critical"] == 1
        assert response.summary.new_by_severity["low"] == 1
        assert response.summary.new_by_severity["high"] == 0
        assert response.summary.changed_files == 3
        assert response.status == GateStatus.FAILED
        assert response.decision == GateDecision.FAIL
