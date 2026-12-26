"""Tests for gate idempotency, authorization, and execution."""
from tests.secret_fixtures import synthetic
from unittest.mock import AsyncMock, MagicMock

import pytest
from pymongo.errors import DuplicateKeyError

from models.base import Severity
from models.gate import GateDecision, GatePolicy, GateRequest, GateRun, GateStatus
from models.project import CredentialSource
from services.gate import service
from services.gate.matching import ComparisonResult
from services.gate.scanner import GateScanOutcome
from services.infrastructure.repository_credentials import (
    INVALID_STORED_TOKEN_MESSAGE,
    WRITE_READ_ONLY_MESSAGE,
)
from services.scanning.base.models import Finding
from utils.repo_clone import RepoCloneError

SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40


def _request(**overrides):
    values = {
        "repository_url": "https://github.com/acme/app.git",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
    }
    values.update(overrides)
    return GateRequest(**values)


def _project(project_id="project-1", token=synthetic('ghp_s', 'ecret'), source="token"):
    project = MagicMock()
    project.id = project_id
    project.repository.url = "https://github.com/acme/app.git"
    project.repository.access_token = token
    project.repository.credential_source = CredentialSource(source)
    project.repository.effective_credential_source = lambda: CredentialSource(
        source
    )
    return project


def _run(**overrides):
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
    # Beanie 1.30 needs an initialized collection for normal construction.
    return GateRun.model_construct(**values)


def _github_run(**overrides):
    values = {
        "trigger": "github_app",
        "policy_source": "server",
        "idempotency_version": 2,
        "github_installation_id": 7,
        "github_pr_number": 3,
        "github_repository_full_name": "acme/app",
        "github_check_name": "ONYX Security Gate",
        "execution_token": synthetic('execu', 'tion-', 'token'),
        "status": GateStatus.RUNNING,
        "started_at": service.utc_now(),
    }
    values.update(overrides)
    return _run(**values)


def _finding(severity: Severity = Severity.CRITICAL, file: str = "src/app.py") -> Finding:
    return Finding(
        id=f"id-{severity.value}-{file}",
        source="semgrep",
        rule_id="R1",
        title="Test finding",
        description="Description",
        severity=severity,
        confidence="HIGH",
        location={"file": file, "line": 1},
    )


def _outcome(findings=None, errors=None, scanners=None, scan_root=None) -> GateScanOutcome:
    return GateScanOutcome(
        findings=findings or [],
        scanners_used=scanners or ["semgrep"],
        scanner_errors=errors or [],
        scan_root=scan_root,
    )


class FakeCloner:
    def __init__(self, error_on_call=None):
        self.calls = []
        self.cleaned = []
        self.error_on_call = error_on_call
        self.fetch_commit_hash = None

    async def clone_repository(
        self,
        repo_url,
        branch=None,
        commit_hash=None,
        depth=1,
        token=None,
        follow_redirects=True,
        fetch_ref=None,
    ):
        self.calls.append(
            {
                "repo_url": repo_url,
                "commit_hash": commit_hash,
                "fetch_ref": fetch_ref,
                "token": token,
                "follow_redirects": follow_redirects,
            }
        )
        if self.error_on_call is not None and len(self.calls) == self.error_on_call:
            raise RepoCloneError("clone failed")
        if fetch_ref:
            return {
                "local_path": "clone-fetch",
                "commit_hash": self.fetch_commit_hash or SHA_B,
            }
        return {
            "local_path": f"clone-{commit_hash[:6]}",
            "commit_hash": commit_hash,
        }

    async def cleanup_repository(self, path):
        self.cleaned.append(path)
        return True


@pytest.fixture
def saved_runs(monkeypatch):
    """Patch GateRun persistence so real documents can be exercised."""
    saved = []

    async def fake_save(self):
        saved.append(self)

    async def fake_insert(self):
        saved.append(self)

    monkeypatch.setattr(GateRun, "save", fake_save)
    monkeypatch.setattr(GateRun, "insert", fake_insert)
    # Beanie 1.30 resolves a collection during normal document construction;
    # these tests do not touch MongoDB.
    monkeypatch.setattr(
        GateRun, "get_motor_collection", classmethod(lambda cls: None)
    )
    return saved


class TestUrlHelpers:
    def test_normalize_strips_git_suffix_and_trailing_slash(self):
        assert service.normalize_repository_url(
            "https://GitHub.com/Acme/App.git/"
        ) == "https://github.com/Acme/App"

    def test_normalize_preserves_the_ssh_user(self):
        assert service.normalize_repository_url(
            "ssh://git@GitHub.com/acme/app.git"
        ) == "ssh://git@github.com/acme/app"

    def test_normalize_converts_scp_style_ssh(self):
        assert service.normalize_repository_url(
            "git@GitHub.com:Acme/App.git/"
        ) == "ssh://git@github.com/Acme/App"

    def test_variants_cover_git_and_trailing_slash(self):
        variants = service.repository_url_variants("https://github.com/acme/app")
        assert "https://github.com/acme/app" in variants
        assert "https://github.com/acme/app.git" in variants
        assert "https://github.com/acme/app/" in variants

    def test_variants_include_the_scp_form_of_ssh_urls(self):
        variants = service.repository_url_variants(
            "ssh://git@github.com/acme/app.git"
        )
        assert "git@github.com:acme/app" in variants
        assert "git@github.com:acme/app.git" in variants

    def test_idempotency_key_is_stable_across_url_variants(self):
        first = service.build_idempotency_key(
            "https://github.com/acme/app", SHA_A, SHA_B, None, "policy"
        )
        second = service.build_idempotency_key(
            "https://github.com/acme/app.git/", SHA_A, SHA_B, None, "policy"
        )
        assert first == second

    def test_idempotency_key_covers_every_evaluation_input(self):
        base = service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_A,
            SHA_B,
            None,
            "policy",
        )
        assert base != service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_C,
            SHA_B,
            None,
            "policy",
        )
        assert base != service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_A,
            SHA_B,
            "https://github.com/fork/app",
            "policy",
        )
        github = service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_A,
            SHA_B,
            None,
            "policy",
            trigger="github_app",
            check_name="ONYX Security Gate",
            installation_id=7,
        )
        assert github != service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_A,
            SHA_B,
            None,
            "policy",
        )
        assert github != service.build_idempotency_key(
            "https://github.com/acme/app",
            SHA_A,
            SHA_B,
            None,
            "policy",
            trigger="github_app",
            check_name="ONYX Security Gate",
            installation_id=8,
        )


class TestCreateOrResetRun:
    async def _patch_lookup(self, monkeypatch, project, permission=True):
        monkeypatch.setattr(service, "validate_repo_url", MagicMock())
        monkeypatch.setattr(
            service.Project, "find_one", AsyncMock(return_value=project)
        )
        monkeypatch.setattr(
            service.project_service,
            "user_has_permission",
            AsyncMock(return_value=permission),
        )

    async def test_creates_a_new_run(self, monkeypatch, saved_runs):
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=None)
        )

        run, reused = await service.create_or_reset_run(_request(), "user-1")

        assert reused is False
        assert run.project_id == "project-1"
        assert run.repository_url == "https://github.com/acme/app"
        assert run.profile_version == "gate-v1"
        assert run.status == GateStatus.QUEUED
        assert len(run.policy_hash) == 64
        assert len(run.idempotency_key) == 64
        assert saved_runs == [run]

    async def test_duplicate_insert_race_returns_the_winner(
        self, monkeypatch, saved_runs
    ):
        existing = _run()
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun,
            "find_one",
            AsyncMock(side_effect=[None, existing]),
        )

        async def duplicate_insert(self):
            raise DuplicateKeyError("duplicate key")

        monkeypatch.setattr(service.GateRun, "insert", duplicate_insert)

        run, reused = await service.create_or_reset_run(_request(), "user-1")

        assert reused is True
        assert run is existing

    async def test_reuses_a_completed_run(self, monkeypatch, saved_runs):
        existing = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(_request(), "user-1")

        assert reused is True
        assert run is existing
        assert saved_runs == []

    async def test_force_resets_a_failed_run(self, monkeypatch, saved_runs):
        existing = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            reason="New blocking findings: 1 critical",
            new_findings=[],
            completed_at=service.utc_now(),
        )
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(
            _request(force=True), "user-1"
        )

        assert reused is False
        assert run.status == GateStatus.QUEUED
        assert run.decision is None
        assert run.reason == ""
        assert run.completed_at is None
        assert saved_runs == [existing]

    async def test_error_run_retries_automatically(self, monkeypatch, saved_runs):
        existing = _run(status=GateStatus.ERROR, decision=GateDecision.ERROR)
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(_request(), "user-1")

        assert reused is False
        assert run.status == GateStatus.QUEUED

    async def test_force_does_not_reset_a_queued_run(
        self, monkeypatch, saved_runs
    ):
        existing = _run(status=GateStatus.QUEUED)
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(
            _request(force=True), "user-1"
        )

        assert reused is True
        assert run.status == GateStatus.QUEUED
        assert saved_runs == []

    async def test_force_requires_manage_settings(
        self, monkeypatch, saved_runs
    ):
        existing = _run(status=GateStatus.FAILED, decision=GateDecision.FAIL)
        await self._patch_lookup(monkeypatch, _project())

        async def permissions(project, user_id, permission):
            return permission == "scan"

        monkeypatch.setattr(
            service.project_service, "user_has_permission", permissions
        )
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        with pytest.raises(service.GatePermissionDenied):
            await service.create_or_reset_run(_request(force=True), "user-1")
        assert saved_runs == []

    async def test_force_reset_clears_stale_github_attempt_state(
        self, monkeypatch, saved_runs
    ):
        from datetime import datetime, timezone

        existing = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            created_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
            github_publish_token=synthetic('publi', 'sh-to', 'ken'),
            github_publish_claimed_at=service.utc_now(),
            execution_token=synthetic('execu', 'tion-', 'token'),
        )
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(
            _request(force=True), "user-1"
        )

        assert reused is False
        assert run.github_publish_token is None
        assert run.github_publish_claimed_at is None
        assert run.execution_token is None
        assert run.created_at > datetime(2025, 1, 1, tzinfo=timezone.utc)

    async def test_retargeted_base_sha_creates_a_new_run(
        self, monkeypatch, saved_runs
    ):
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=None)
        )

        run, reused = await service.create_or_reset_run(_request(), "user-1")

        assert reused is False
        assert run.base_sha == SHA_A
        assert run.status == GateStatus.QUEUED
        assert run.idempotency_version == 2
        assert saved_runs == [run]

    async def test_running_run_is_not_reset_even_with_force(
        self, monkeypatch, saved_runs
    ):
        existing = _run(status=GateStatus.RUNNING)
        await self._patch_lookup(monkeypatch, _project())
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, reused = await service.create_or_reset_run(
            _request(force=True), "user-1"
        )

        assert reused is True
        assert run.status == GateStatus.RUNNING

    async def test_missing_project_raises(self, monkeypatch, saved_runs):
        await self._patch_lookup(monkeypatch, None)
        with pytest.raises(service.GateProjectNotFound):
            await service.create_or_reset_run(_request(), "user-1")

    async def test_missing_permission_raises(self, monkeypatch, saved_runs):
        await self._patch_lookup(monkeypatch, _project(), permission=False)
        with pytest.raises(service.GatePermissionDenied):
            await service.create_or_reset_run(_request(), "user-1")

    async def test_invalid_clone_url_raises_validation_error(
        self, monkeypatch, saved_runs
    ):
        monkeypatch.setattr(
            service,
            "validate_repo_url",
            MagicMock(side_effect=RepoCloneError("Repository host is not allowed")),
        )
        with pytest.raises(service.GateValidationError, match="not allowed"):
            await service.create_or_reset_run(_request(), "user-1")


class TestGetRunForUser:
    async def test_creator_can_read(self, monkeypatch):
        run = _run()
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=_project())
        )
        monkeypatch.setattr(
            service.project_service,
            "user_has_permission",
            AsyncMock(return_value=True),
        )
        assert await service.get_run_for_user("gate-1", "user-1") is run

    async def test_removed_creator_loses_access(self, monkeypatch):
        run = _run()
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=_project())
        )
        monkeypatch.setattr(
            service.project_service,
            "user_has_permission",
            AsyncMock(return_value=False),
        )
        with pytest.raises(service.GateNotFound):
            await service.get_run_for_user("gate-1", "user-1")

    async def test_deleted_project_keeps_creator_access(self, monkeypatch):
        run = _run()
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=None)
        )
        assert await service.get_run_for_user("gate-1", "user-1") is run

    async def test_project_member_with_scan_permission_can_read(self, monkeypatch):
        run = _run()
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=_project())
        )
        monkeypatch.setattr(
            service.project_service,
            "user_has_permission",
            AsyncMock(return_value=True),
        )
        assert await service.get_run_for_user("gate-1", "user-2") is run

    async def test_other_user_gets_not_found(self, monkeypatch):
        run = _run()
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        monkeypatch.setattr(
            service.Project, "get", AsyncMock(return_value=_project())
        )
        monkeypatch.setattr(
            service.project_service,
            "user_has_permission",
            AsyncMock(return_value=False),
        )
        with pytest.raises(service.GateNotFound):
            await service.get_run_for_user("gate-1", "user-2")

    async def test_missing_run_gets_not_found(self, monkeypatch):
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=None)
        )
        with pytest.raises(service.GateNotFound):
            await service.get_run_for_user("gate-1", "user-1")


class TestExecuteGateRun:
    def _patch_execution(self, monkeypatch, run, cloner, scans, project=None):
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        monkeypatch.setattr(
            service.Project,
            "get",
            AsyncMock(return_value=project or _project()),
        )
        monkeypatch.setattr(service, "GitRepoCloner", lambda: cloner)
        monkeypatch.setattr(
            service,
            "detect_changed_files",
            MagicMock(return_value={"src/app.py"}),
        )
        monkeypatch.setattr(
            service, "run_gate_scan", AsyncMock(side_effect=scans)
        )

    async def test_new_critical_fails_and_cleans_up(
        self, monkeypatch, saved_runs
    ):
        run = _run()
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch,
            run,
            cloner,
            [_outcome(), _outcome(findings=[_finding()])],
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.FAILED
        assert run.decision == GateDecision.FAIL
        assert len(run.new_findings) == 1
        assert run.new_findings[0].severity == Severity.CRITICAL
        assert run.base_findings_count == 0
        assert run.head_findings_count == 1
        assert run.changed_files_count == 1
        assert run.ignored_findings_count == 0
        assert run.scanners_used == ["semgrep"]
        assert run.completed_at is not None
        assert run.duration_seconds is not None
        assert [call["token"] for call in cloner.calls] == [
            "ghp_secret",
            "ghp_secret",
        ]
        assert [call["follow_redirects"] for call in cloner.calls] == [
            False,
            False,
        ]
        assert (
            service.run_gate_scan.await_args_list[1].kwargs["suppression_root"]
            == "clone-aaaaaa"
        )
        assert [
            call.kwargs["include_paths"]
            for call in service.run_gate_scan.await_args_list
        ] == [{"src/app.py"}, {"src/app.py"}]
        assert cloner.cleaned == ["clone-aaaaaa", "clone-bbbbbb"]
        assert saved_runs[-1] is run

    async def test_no_new_findings_passes(self, monkeypatch, saved_runs):
        run = _run()
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.PASSED
        assert run.decision == GateDecision.PASS
        assert "No new findings" in run.reason

    async def test_comparison_uses_scan_mirrors(self, monkeypatch, saved_runs):
        run = _run()
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch,
            run,
            cloner,
            [
                _outcome(scan_root="base-mirror"),
                _outcome(scan_root="head-mirror"),
            ],
        )
        compare = MagicMock(return_value=ComparisonResult())
        monkeypatch.setattr(service, "compare_findings", compare)

        await service.execute_gate_run("gate-1")

        assert compare.call_args.args[1] == "base-mirror"
        assert compare.call_args.args[3] == "head-mirror"

    async def test_fork_on_a_different_host_gets_no_token(
        self, monkeypatch, saved_runs
    ):
        run = _run(head_repository_url="https://gitlab.com/fork/app")
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1")

        assert cloner.calls[0]["token"] == "ghp_secret"
        assert cloner.calls[1]["token"] is None
        assert cloner.calls[1]["repo_url"] == "https://gitlab.com/fork/app"

    async def test_fork_on_the_same_host_gets_the_token(
        self, monkeypatch, saved_runs
    ):
        run = _run(head_repository_url="https://github.com/fork/app")
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1")

        assert cloner.calls[1]["token"] == "ghp_secret"

    async def test_fork_with_an_insecure_scheme_gets_no_token(
        self, monkeypatch, saved_runs
    ):
        run = _run(head_repository_url="http://github.com/fork/app")
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1")

        assert cloner.calls[1]["token"] is None

    async def test_clone_failure_records_error(self, monkeypatch, saved_runs):
        run = _run()
        cloner = FakeCloner(error_on_call=1)
        self._patch_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.ERROR
        assert run.decision == GateDecision.ERROR
        assert "clone failed" in run.error_message
        assert cloner.cleaned == []

    async def test_connection_backed_project_rejected_before_clone(
        self, monkeypatch, saved_runs
    ):
        run = _run()
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch,
            run,
            cloner,
            [_outcome(), _outcome()],
            project=_project(source="github_connection", token=None),
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.ERROR
        assert run.decision == GateDecision.ERROR
        assert run.error_message == WRITE_READ_ONLY_MESSAGE
        assert cloner.calls == []
        assert service.run_gate_scan.await_count == 0
        assert saved_runs[-1] is run

    async def test_undecryptable_project_token_rejected_before_clone(
        self, monkeypatch, saved_runs
    ):
        run = _run()
        cloner = FakeCloner()
        ciphertext = "enc:v1:not-a-valid-fernet-token"
        self._patch_execution(
            monkeypatch,
            run,
            cloner,
            [_outcome(), _outcome()],
            project=_project(source="token", token=ciphertext),
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.ERROR
        assert run.decision == GateDecision.ERROR
        assert run.error_message == INVALID_STORED_TOKEN_MESSAGE
        assert "not-a-valid-fernet-token" not in run.error_message
        assert cloner.calls == []
        assert service.run_gate_scan.await_count == 0

    async def test_scanner_error_fails_closed_by_default(
        self, monkeypatch, saved_runs
    ):
        run = _run()
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch,
            run,
            cloner,
            [_outcome(), _outcome(errors=["semgrep: timeout"])],
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.ERROR
        assert run.decision == GateDecision.ERROR
        assert run.scanner_errors == ["semgrep: timeout"]
        assert "scanner error" in run.reason
        assert cloner.cleaned == ["clone-aaaaaa", "clone-bbbbbb"]

    async def test_scan_errors_can_be_allowed(self, monkeypatch, saved_runs):
        run = _run(policy=GatePolicy(fail_on_scan_error=False))
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch,
            run,
            cloner,
            [_outcome(), _outcome(errors=["semgrep: timeout"])],
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.PASSED
        assert run.decision == GateDecision.PASS
        assert run.scanner_errors == ["semgrep: timeout"]
        assert run.error_message is None

    async def test_cleanup_runs_when_scanning_raises(
        self, monkeypatch, saved_runs
    ):
        run = _run()
        cloner = FakeCloner()
        self._patch_execution(
            monkeypatch, run, cloner, [RuntimeError("scan exploded")]
        )

        await service.execute_gate_run("gate-1")

        assert run.status == GateStatus.ERROR
        assert "scan exploded" in run.error_message
        assert cloner.cleaned == ["clone-aaaaaa", "clone-bbbbbb"]


class TestGitHubExecution:
    def _patch_github_execution(
        self, monkeypatch, run, cloner, scans
    ):
        monkeypatch.setattr(
            service.GateRun, "find_one", AsyncMock(return_value=run)
        )
        monkeypatch.setattr(
            service.GitHubInstallation,
            "find_one",
            AsyncMock(return_value=MagicMock(suspended_at=None)),
        )
        monkeypatch.setattr(
            service.github_app_client,
            "get_installation_token",
            AsyncMock(return_value="installation-token"),
        )
        monkeypatch.setattr(service, "GitRepoCloner", lambda: cloner)
        monkeypatch.setattr(
            service,
            "detect_changed_files",
            MagicMock(return_value={"src/app.py"}),
        )
        monkeypatch.setattr(
            service, "run_gate_scan", AsyncMock(side_effect=scans)
        )

    def _patch_terminal_update(self, monkeypatch, run):
        collection = MagicMock()
        collection.find_one_and_update = AsyncMock(
            return_value=run.model_dump(mode="python")
        )
        monkeypatch.setattr(
            service.GateRun,
            "get_motor_collection",
            classmethod(lambda cls: collection),
        )
        return collection

    async def test_github_run_uses_installation_token_and_pr_ref(
        self, monkeypatch
    ):
        run = _github_run()
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        collection = self._patch_terminal_update(monkeypatch, run)

        await service.execute_gate_run("gate-1", execution_token=synthetic('execu', 'tion-', 'token'))

        assert cloner.calls[0]["repo_url"] == "https://github.com/acme/app"
        assert cloner.calls[0]["commit_hash"] == SHA_A
        assert cloner.calls[0]["token"] == "installation-token"
        assert cloner.calls[0]["fetch_ref"] is None
        assert cloner.calls[1]["repo_url"] == "https://github.com/acme/app"
        assert cloner.calls[1]["commit_hash"] is None
        assert cloner.calls[1]["fetch_ref"] == "pull/3/head"
        assert cloner.calls[1]["token"] == "installation-token"
        assert cloner.cleaned == ["clone-aaaaaa", "clone-fetch"]
        filter_doc, update = collection.find_one_and_update.await_args.args
        assert filter_doc["execution_token"] == "execution-token"
        assert filter_doc["status"] == "running"
        assert update["$set"]["execution_token"] is None
        assert update["$set"]["status"] == run.status.value
        assert "github_pending" not in update["$set"]

    async def test_missing_installation_fails_before_cloning(self, monkeypatch):
        run = _github_run()
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        monkeypatch.setattr(
            service.GitHubInstallation,
            "find_one",
            AsyncMock(return_value=None),
        )
        self._patch_terminal_update(monkeypatch, run)

        await service.execute_gate_run("gate-1", execution_token=synthetic('execu', 'tion-', 'token'))

        assert cloner.calls == []
        assert run.status == GateStatus.ERROR
        assert "installation is unavailable" in run.error_message
        assert service.run_gate_scan.await_count == 0

    async def test_suspended_installation_fails_before_cloning(
        self, monkeypatch
    ):
        run = _github_run()
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        monkeypatch.setattr(
            service.GitHubInstallation,
            "find_one",
            AsyncMock(return_value=MagicMock(suspended_at=service.utc_now())),
        )
        self._patch_terminal_update(monkeypatch, run)

        await service.execute_gate_run("gate-1", execution_token=synthetic('execu', 'tion-', 'token'))

        assert cloner.calls == []
        assert run.status == GateStatus.ERROR

    async def test_non_https_captured_url_fails_before_cloning(
        self, monkeypatch
    ):
        run = _github_run(repository_url="http://github.com/acme/app")
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        self._patch_terminal_update(monkeypatch, run)

        await service.execute_gate_run("gate-1", execution_token=synthetic('execu', 'tion-', 'token'))

        assert cloner.calls == []
        assert run.status == GateStatus.ERROR
        assert "not HTTPS" in run.error_message

    async def test_pr_ref_sha_mismatch_fails_closed(self, monkeypatch):
        run = _github_run()
        cloner = FakeCloner()
        cloner.fetch_commit_hash = SHA_C
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        self._patch_terminal_update(monkeypatch, run)

        await service.execute_gate_run("gate-1", execution_token=synthetic('execu', 'tion-', 'token'))

        assert run.status == GateStatus.ERROR
        assert "does not match" in run.error_message
        assert service.run_gate_scan.await_count == 0

    async def test_lost_execution_token_discards_before_scan(
        self, monkeypatch
    ):
        run = _github_run(execution_token=synthetic('other', '-toke', 'n'))
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )

        await service.execute_gate_run("gate-1", execution_token=synthetic('execu', 'tion-', 'token'))

        assert cloner.calls == []
        assert run.status == GateStatus.RUNNING
        assert service.run_gate_scan.await_count == 0

    async def test_conditional_terminal_save_losing_the_claim_discards_result(
        self, monkeypatch
    ):
        run = _github_run()
        cloner = FakeCloner()
        self._patch_github_execution(
            monkeypatch, run, cloner, [_outcome(), _outcome()]
        )
        collection = MagicMock()
        collection.find_one_and_update = AsyncMock(return_value=None)
        monkeypatch.setattr(
            service.GateRun,
            "get_motor_collection",
            classmethod(lambda cls: collection),
        )

        await service.execute_gate_run("gate-1", execution_token=synthetic('execu', 'tion-', 'token'))

        filter_doc, _update = collection.find_one_and_update.await_args.args
        assert filter_doc["execution_token"] == "execution-token"
        assert run.status == GateStatus.PASSED
