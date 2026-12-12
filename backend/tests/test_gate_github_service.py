"""Tests for GitHub gate run creation, checks, execution, and publishing."""
from unittest.mock import AsyncMock, MagicMock

import pytest
from pymongo.errors import DuplicateKeyError

from models.base import SeverityLevel
from models.gate import (
    GateDecision,
    GateFinding,
    GatePolicy,
    GateRun,
    GateStatus,
)
from models.github_app import GitHubGateConfig
from services.gate import service as gate_service
from services.github_app import checks
from services.github_app.client import GitHubAppError
from utils.datetime_utils import utc_now

SHA_A = "a" * 40
SHA_B = "b" * 40
SHA_C = "c" * 40


def _finding(
    severity=SeverityLevel.CRITICAL,
    file="src/app.py",
    rule_id="R1",
    title="Test finding",
):
    return GateFinding(
        rule_id=rule_id,
        title=title,
        description="Description",
        severity=severity,
        source="semgrep",
        file=file,
        line=3,
    )


def _run(**overrides):
    values = {
        "gate_id": "gate-1",
        "project_id": "project-1",
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
        "policy_hash": "policy-hash",
        "idempotency_key": "key",
        "created_by": "system:github-app",
        "trigger": "github_app",
        "policy_source": "server",
        "idempotency_version": 2,
        "github_installation_id": 7,
        "github_pr_number": 3,
        "github_repository_full_name": "acme/app",
        "github_check_name": "ONYX Security Gate",
        "github_event_at": utc_now(),
        "completed_at": utc_now(),
    }
    values.update(overrides)
    return GateRun.model_construct(**values)


def _run_doc(**overrides):
    run = _run(**overrides)
    return run.model_dump(mode="python")


def _project():
    project = MagicMock()
    project.id = "project-1"
    project.repository.url = "https://github.com/acme/app.git"
    return project


def _config(policy=None, check_name="ONYX Security Gate"):
    return GitHubGateConfig.model_construct(
        project_id="project-1",
        installation_id=7,
        repository_full_name="acme/app",
        enabled=True,
        policy=policy or GatePolicy(),
        check_name=check_name,
    )


def _github_key(
    base_sha=SHA_A,
    head_sha=SHA_B,
    policy=None,
    check_name="ONYX Security Gate",
    installation_id=7,
):
    return gate_service.build_github_evaluation_inputs(
        repository_url="https://github.com/acme/app",
        base_sha=base_sha,
        head_sha=head_sha,
        policy=policy or GatePolicy(),
        check_name=check_name,
        installation_id=installation_id,
        pr_number=3,
        event_at=utc_now(),
    )["idempotency_key"]


class FakeGitHubClient:
    def __init__(self):
        self.updated = []
        self.created = []
        self.listed = []
        self.update_errors = []

    async def update_check_run(self, full_name, installation_id, check_id, payload):
        if self.update_errors:
            error = self.update_errors.pop(0)
            if error is not None:
                raise error
        self.updated.append((check_id, payload))
        return {"id": check_id}

    async def create_check_run(self, full_name, installation_id, payload):
        self.created.append(payload)
        return {"id": 55}

    async def list_check_runs(self, full_name, installation_id, ref, check_name):
        return list(self.listed)


class FakeCollection:
    def __init__(self, results=None):
        self.results = list(results or [])
        self.calls = []

    async def find_one_and_update(self, filter_doc, update_doc, return_document=None):
        self.calls.append((filter_doc, update_doc))
        if not self.results:
            return None
        return self.results.pop(0)


@pytest.fixture
def fake_client(monkeypatch):
    client = FakeGitHubClient()
    monkeypatch.setattr(checks, "github_app_client", client)
    return client


@pytest.fixture
def fake_collection(monkeypatch):
    collection = FakeCollection()
    monkeypatch.setattr(
        GateRun, "get_motor_collection", classmethod(lambda cls: collection)
    )
    return collection


class TestConclusionAndRendering:
    @pytest.mark.parametrize(
        ("status", "decision", "findings", "errors", "expected"),
        [
            (GateStatus.PASSED, GateDecision.PASS, [], [], "success"),
            (GateStatus.PASSED, GateDecision.PASS, [_finding(SeverityLevel.MEDIUM)], [], "neutral"),
            (GateStatus.PASSED, GateDecision.PASS, [], ["scanner failed"], "neutral"),
            (GateStatus.FAILED, GateDecision.FAIL, [_finding()], [], "failure"),
            (GateStatus.ERROR, GateDecision.ERROR, [], ["boom"], "failure"),
        ],
    )
    def test_conclusion_mapping(self, status, decision, findings, errors, expected):
        run = _run(status=status, decision=decision, new_findings=findings, scanner_errors=errors)
        assert checks.conclusion_for_run(run) == expected

    def test_summary_escapes_html_and_markdown(self):
        run = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            new_findings=[_finding()],
            scanner_errors=["<script>*bold*</script>"],
            scanners_used=["semgrep"],
            changed_files_count=2,
            base_findings_count=3,
            head_findings_count=4,
            ignored_findings_count=1,
        )
        summary = checks.render_summary(run)
        assert "<script>" not in summary
        assert "&lt;script&gt;" in summary
        assert "\\*bold\\*" in summary
        assert "Gate ID: `gate-1`" in summary

    def test_annotations_skip_unsafe_paths_and_cap(self):
        run = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            new_findings=[
                _finding(file="/etc/passwd"),
                _finding(file="../escape.py"),
                _finding(file="src\\windows.py"),
                _finding(file="src/ok.py"),
            ],
        )
        annotations = checks.build_annotations(run)
        assert [item["path"] for item in annotations] == ["src/ok.py"]
        assert annotations[0]["start_line"] == 3
        assert annotations[0]["annotation_level"] == "failure"

    def test_annotations_are_limited_to_fifty(self):
        run = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            new_findings=[_finding(file=f"src/{index}.py") for index in range(60)],
        )
        assert len(checks.build_annotations(run)) == 50
        assert "Showing first 50 of 60" in checks.build_check_output(run)["summary"]


class TestCheckResolution:
    async def test_reopens_the_stored_check_id(self, fake_client):
        run = _run(github_check_run_id=11)
        assert await checks.start_or_reopen_check(run) == 11
        assert fake_client.updated[0][0] == 11
        assert fake_client.updated[0][1]["status"] == "in_progress"

    async def test_404_falls_back_to_external_id(self, fake_client):
        fake_client.update_errors = [GitHubAppError(404, "Not Found")]
        fake_client.listed = [{"id": 22, "external_id": "gate-1"}]
        run = _run(github_check_run_id=11)
        assert await checks.start_or_reopen_check(run) == 22
        assert [call[0] for call in fake_client.updated] == [22]

    async def test_missing_check_is_created(self, fake_client):
        fake_client.listed = []
        run = _run()
        assert await checks.start_or_reopen_check(run) == 55
        assert fake_client.created[0]["external_id"] == "gate-1"
        assert fake_client.created[0]["status"] == "in_progress"

    async def test_foreign_same_name_check_is_not_adopted(self, fake_client):
        fake_client.listed = [{"id": 99, "external_id": "other-gate"}]
        with pytest.raises(checks.CheckContextCollision):
            await checks.start_or_reopen_check(_run())
        assert fake_client.created == []

    async def test_all_duplicate_external_ids_are_reopened(self, fake_client):
        fake_client.listed = [
            {"id": 22, "external_id": "gate-1"},
            {"id": 23, "external_id": "gate-1"},
        ]
        assert await checks.start_or_reopen_check(_run()) == 22
        assert [call[0] for call in fake_client.updated] == [22, 23]


class TestPublishing:
    async def test_claim_denial_does_nothing(self, fake_client, fake_collection):
        await checks.publish_check_result(_run(status=GateStatus.PASSED, decision=GateDecision.PASS))
        assert fake_client.updated == []
        assert fake_collection.calls[0][0]["trigger"] == "github_app"

    async def test_completes_the_existing_check_and_sets_the_marker(
        self, fake_client, fake_collection
    ):
        fake_collection.results = [_run_doc(github_check_run_id=11), None]
        run = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)

        await checks.publish_check_result(run)

        assert fake_client.updated[0][0] == 11
        assert fake_client.updated[0][1]["status"] == "completed"
        assert fake_client.updated[0][1]["conclusion"] == "success"
        final_filter, final_update = fake_collection.calls[-1]
        assert final_filter["gate_id"] == "gate-1"
        assert "github_publish_token" in final_filter
        assert final_update["$set"]["github_check_run_id"] == 11
        assert "github_check_published_at" in final_update["$set"]

    async def test_missing_check_is_created_completed(
        self, fake_client, fake_collection
    ):
        fake_collection.results = [_run_doc(github_check_run_id=None), None]
        fake_client.listed = []
        run = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)

        await checks.publish_check_result(run)

        assert fake_client.created[0]["status"] == "completed"
        assert fake_client.created[0]["conclusion"] == "success"

    async def test_foreign_collision_marks_the_run_error(
        self, fake_client, fake_collection
    ):
        fake_collection.results = [_run_doc(github_check_run_id=None), None]
        fake_client.listed = [{"id": 99, "external_id": "other"}]
        run = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)

        await checks.publish_check_result(run)

        assert fake_client.created == []
        assert fake_collection.calls[-1][1]["$set"]["status"] == "error"
        assert "github_check_published_at" not in fake_collection.calls[-1][1]["$set"] or fake_collection.calls[-1][1]["$set"]["github_check_published_at"] is None

    async def test_422_retries_without_annotations(
        self, fake_client, fake_collection
    ):
        fake_collection.results = [
            _run_doc(
                github_check_run_id=11,
                status=GateStatus.FAILED,
                decision=GateDecision.FAIL,
                new_findings=[_finding(file="src/app.py")],
            ),
            None,
        ]
        fake_client.update_errors = [GitHubAppError(422, "Validation Failed"), None]
        run = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            new_findings=[_finding(file="src/app.py")],
        )

        await checks.publish_check_result(run)

        assert len(fake_client.updated) == 1
        assert fake_client.updated[0][1]["output"]["annotations"] == []
        assert fake_client.updated[0][1]["conclusion"] == "failure"

    async def test_publish_failure_clears_the_claim(
        self, fake_client, fake_collection
    ):
        fake_collection.results = [_run_doc(github_check_run_id=11), None]
        fake_client.update_errors = [GitHubAppError(500, "boom")]
        run = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)

        await checks.publish_check_result(run)

        assert fake_collection.calls[-1][1]["$set"]["github_publish_token"] is None
        assert fake_collection.calls[-1][1]["$set"]["github_publish_claimed_at"] is None


@pytest.fixture
def github_saved_runs(monkeypatch):
    saved = []

    async def fake_save(self):
        saved.append(self)

    async def fake_insert(self):
        saved.append(self)

    monkeypatch.setattr(GateRun, "save", fake_save)
    monkeypatch.setattr(GateRun, "insert", fake_insert)
    monkeypatch.setattr(
        GateRun, "get_motor_collection", classmethod(lambda cls: None)
    )
    return saved


class TestCreateGitHubRun:
    async def test_new_run_persists_server_policy_and_github_fields(
        self, monkeypatch, github_saved_runs
    ):
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=None)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="Acme/App",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is True
        assert run.trigger == "github_app"
        assert run.policy_source == "server"
        assert run.idempotency_version == 2
        assert run.created_by == "system:github-app"
        assert run.repository_url == "https://github.com/acme/app"
        assert run.github_repository_full_name == "acme/app"
        assert run.github_installation_id == 7
        assert run.github_pr_number == 3
        assert run.github_check_name == "ONYX Security Gate"
        assert run.github_check_run_id is None
        assert run.github_check_published_at is None
        assert run.github_pending is None
        assert run.github_reevaluation_count == 0
        assert github_saved_runs == [run]

    async def test_duplicate_insert_reloads_the_natural_key(
        self, monkeypatch, github_saved_runs
    ):
        existing = _run(
            status=GateStatus.PASSED,
            decision=GateDecision.PASS,
            idempotency_key=_github_key(),
            github_check_run_id=11,
            github_check_published_at=utc_now(),
        )
        monkeypatch.setattr(
            GateRun,
            "find_one",
            AsyncMock(side_effect=[None, existing]),
        )

        async def duplicate_insert(self):
            raise DuplicateKeyError("duplicate key")

        monkeypatch.setattr(GateRun, "insert", duplicate_insert)

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert run is existing
        assert should_start is False

    async def test_stale_event_does_not_change_a_queued_run(
        self, monkeypatch, fake_collection
    ):
        older = utc_now()
        existing = _run(
            status=GateStatus.QUEUED,
            github_event_at=utc_now(),
        )
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_C,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=older,
        )

        assert run is existing
        assert should_start is True
        assert fake_collection.calls == []

    async def test_published_duplicate_does_not_start(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.PASSED,
            decision=GateDecision.PASS,
            idempotency_key=_github_key(),
            github_check_published_at=utc_now(),
        )
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert run is existing
        assert should_start is False
        assert fake_collection.calls == []

    async def test_unpublished_terminal_run_is_republished_without_reset(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            idempotency_key=_github_key(),
            github_check_published_at=None,
        )
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert run is existing
        assert should_start is True
        assert fake_collection.calls == []

    async def test_error_run_with_the_same_inputs_is_requeued(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.ERROR,
            decision=GateDecision.ERROR,
            idempotency_key=_github_key(),
            completed_at=utc_now(),
        )
        queued_doc = _run_doc(
            status=GateStatus.QUEUED,
            decision=None,
            github_check_run_id=11,
            idempotency_key=_github_key(),
        )
        fake_collection.results = [queued_doc]
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is True
        assert run.status == GateStatus.QUEUED
        update = fake_collection.calls[0][1]
        assert update["$set"]["status"] == "queued"
        assert update["$set"]["github_reevaluation_count"] == 0
        assert "github_check_run_id" not in update["$set"]

    async def test_queued_run_replaces_its_snapshot_in_place(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.QUEUED,
            base_sha=SHA_C,
            idempotency_key="old-key",
            github_reevaluation_count=1,
            github_check_run_id=11,
            github_event_at=utc_now(),
        )
        queued_doc = _run_doc(
            status=GateStatus.QUEUED,
            base_sha=SHA_A,
            github_check_run_id=11,
            github_reevaluation_count=1,
        )
        fake_collection.results = [queued_doc]
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is True
        update = fake_collection.calls[0][1]
        assert update["$set"]["base_sha"] == SHA_A
        assert update["$set"]["github_reevaluation_count"] == 1
        assert update["$set"]["status"] == "queued"
        assert "github_check_run_id" not in update["$set"]

    async def test_running_run_records_only_the_pending_snapshot(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.RUNNING,
            base_sha=SHA_C,
            idempotency_key="old-key",
            github_event_at=utc_now(),
        )
        fake_collection.results = [_run_doc(status=GateStatus.RUNNING)]
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is False
        filter_doc, update = fake_collection.calls[0]
        assert filter_doc["status"] == "running"
        assert update["$set"]["github_pending"]["base_sha"] == SHA_A
        assert update["$set"]["github_pending"]["installation_id"] == 7

    async def test_terminal_run_resets_the_same_check_context(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.FAILED,
            decision=GateDecision.FAIL,
            completed_at=utc_now(),
            base_sha=SHA_C,
            idempotency_key="old-key",
            github_check_run_id=11,
            github_reevaluation_count=2,
            new_findings=[_finding()],
            github_check_published_at=utc_now(),
        )
        queued_doc = _run_doc(
            status=GateStatus.QUEUED,
            base_sha=SHA_A,
            github_check_run_id=11,
        )
        fake_collection.results = [queued_doc]
        monkeypatch.setattr(
            GateRun, "find_one", AsyncMock(return_value=existing)
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is True
        filter_doc, update = fake_collection.calls[0]
        assert filter_doc["completed_at"] == existing.completed_at
        assert filter_doc["idempotency_key"] == "old-key"
        assert update["$set"]["status"] == "queued"
        assert update["$set"]["github_reevaluation_count"] == 0
        assert update["$set"]["new_findings"] == []
        assert update["$set"]["github_check_published_at"] is None
        assert "github_check_run_id" not in update["$set"]

    async def test_lost_conditional_update_reloads_and_retries_once(
        self, monkeypatch, fake_collection
    ):
        existing = _run(
            status=GateStatus.QUEUED,
            base_sha=SHA_C,
            idempotency_key="old-key",
        )
        queued_doc = _run_doc(
            status=GateStatus.QUEUED,
            base_sha=SHA_A,
            idempotency_key=_github_key(),
        )
        fake_collection.results = [None, queued_doc]
        monkeypatch.setattr(
            GateRun,
            "find_one",
            AsyncMock(side_effect=[existing, existing]),
        )

        run, should_start = await gate_service.create_github_run(
            project=_project(),
            config=_config(),
            base_sha=SHA_A,
            head_sha=SHA_B,
            pr_number=3,
            repository_full_name="acme/app",
            installation_id=7,
            event_at=utc_now(),
        )

        assert should_start is True
        assert len(fake_collection.calls) == 2
        assert run.base_sha == SHA_A
