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
    GitHubPendingEvaluation,
)
from models.github_app import (
    GitHubGateConfigRequest,
)
from utils.datetime_utils import utc_now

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


class TestGitHubGateModels:
    def test_check_name_is_trimmed_bounded_and_control_free(self):
        request = GitHubGateConfigRequest(
            installation_id=1, check_name="  ONYX Security Gate  "
        )
        assert request.check_name == "ONYX Security Gate"

        with pytest.raises(ValidationError):
            GitHubGateConfigRequest(installation_id=1, check_name="")
        with pytest.raises(ValidationError):
            GitHubGateConfigRequest(installation_id=1, check_name="x" * 101)
        with pytest.raises(ValidationError):
            GitHubGateConfigRequest(installation_id=1, check_name="bad\nname")

    def test_repository_full_name_is_canonical_lowercase(self):
        request = GitHubGateConfigRequest(
            installation_id=1, repository_full_name="Acme/App"
        )
        assert request.repository_full_name == "acme/app"

        with pytest.raises(ValidationError):
            GitHubGateConfigRequest(
                installation_id=1, repository_full_name="not-a-full-name"
            )

    def test_gate_run_github_fields_have_api_defaults(self):
        run = GateRun.model_construct(
            gate_id="gate-1",
            project_id="project-1",
            repository_url="https://github.com/acme/app",
            base_sha=SHA_A,
            head_sha=SHA_B,
            policy_hash="policy-hash",
            idempotency_key="key",
            created_by="user-1",
        )
        assert run.trigger == "api"
        assert run.policy_source == "request"
        assert run.idempotency_version == 1
        assert run.github_installation_id is None
        assert run.github_pending is None
        assert run.github_reevaluation_count == 0
        assert run.execution_token is None
        assert run.github_publish_token is None

    def test_response_maps_github_fields(self):
        run = GateRun.model_construct(
            gate_id="gate-1",
            project_id="project-1",
            repository_url="https://github.com/acme/app",
            base_sha=SHA_A,
            head_sha=SHA_B,
            policy_hash="policy-hash",
            idempotency_key="key",
            created_by="user-1",
            trigger="github_app",
            policy_source="server",
            github_pr_number=7,
            github_check_run_id=99,
        )
        response = run.to_response()
        assert response.trigger == "github_app"
        assert response.policy_source == "server"
        assert response.github_pr_number == 7
        assert response.github_check_run_id == 99

    def test_pending_evaluation_round_trips(self):
        pending = GitHubPendingEvaluation(
            base_sha=SHA_A,
            policy=GatePolicy(),
            installation_id=1,
            pr_number=7,
            event_at=utc_now(),
        )
        assert pending.base_sha == SHA_A
        assert pending.policy.fail_on_new

    def test_settings_reject_an_insecure_github_api_url(self):
        from config import Settings

        with pytest.raises(ValidationError):
            Settings(
                mongodb_uri="mongodb://localhost/test",
                secret_key="x" * 32,
                github_api_url="http://api.github.com",
            )
