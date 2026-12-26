"""Tests for stale gate-run reconciliation and check republishing."""
from tests.secret_fixtures import synthetic, literal
import asyncio
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from models.base import SeverityLevel
from models.gate import (
    DEFAULT_FAIL_ON_NEW,
    DEFAULT_WARN_ON_NEW,
    GateDecision,
    GateFinding,
    GatePolicy,
    GateRun,
    GateStatus,
    GitHubPendingEvaluation,
)
from services.gate import recovery
from services.gate import service as gate_service
from utils.datetime_utils import utc_now

SHA_A = "a" * 40
SHA_B = "b" * 40


def _finding():
    return GateFinding(
        rule_id="R1",
        title="Finding",
        description="",
        severity=SeverityLevel.CRITICAL,
        source="semgrep",
        file="src/app.py",
        line=1,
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
        "github_event_at": utc_now() - timedelta(hours=2),
        "created_at": utc_now() - timedelta(hours=2),
    }
    values.update(overrides)
    return GateRun.model_construct(**values)


def _doc(run):
    return run.model_dump(mode="python")


class FakeCollection:
    def __init__(self, results=None):
        self.results = list(results or [])
        self.calls = []

    async def find_one_and_update(
        self, filter_doc, update_doc, return_document=None
    ):
        self.calls.append((filter_doc, update_doc))
        if not self.results:
            return None
        document = self.results.pop(0)
        for key, value in update_doc.get("$set", {}).items():
            document[key] = value
        return document


@pytest.fixture
def env(monkeypatch):
    stale = AsyncMock(return_value=[])
    terminal = AsyncMock(return_value=[])
    publish = AsyncMock(return_value=True)
    schedule = MagicMock()
    collection = FakeCollection()

    monkeypatch.setattr(recovery, "_load_stale_runs", stale)
    monkeypatch.setattr(recovery, "_load_terminal_github_runs", terminal)
    monkeypatch.setattr(recovery, "publish_check_result", publish)
    monkeypatch.setattr(recovery, "_schedule_github_gate", schedule)
    monkeypatch.setattr(
        GateRun,
        "get_motor_collection",
        classmethod(lambda cls: collection),
    )
    return SimpleNamespace(
        stale=stale,
        terminal=terminal,
        publish=publish,
        schedule=schedule,
        collection=collection,
    )


@pytest.fixture(autouse=True)
def _enable_github_app(monkeypatch):
    monkeypatch.setattr(recovery.settings, "github_app_enabled", True)


@pytest.mark.asyncio
async def test_stale_run_is_reconciled_and_its_check_fails(env):
    run = _run(
        status=GateStatus.RUNNING,
        started_at=utc_now() - timedelta(hours=2),
        new_findings=[_finding()],
        scanner_errors=["old error"],
        scanners_used=["semgrep"],
        changed_files_count=2,
        base_findings_count=3,
        head_findings_count=4,
        ignored_findings_count=1,
        executor="worker-1",
        execution_token=synthetic('token', '-1'),
        github_pending=GitHubPendingEvaluation(
            base_sha=SHA_A,
            policy=GatePolicy(),
            installation_id=7,
            pr_number=3,
            event_at=utc_now(),
        ),
        github_check_published_at=utc_now(),
        github_publish_token=synthetic('publi', 'sh-to', 'ken'),
        github_publish_claimed_at=utc_now(),
    )
    env.stale.return_value = [run]
    env.collection.results = [_doc(run)]

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 1
    filter_doc, update_doc = env.collection.calls[0]
    assert filter_doc["gate_id"] == "gate-1"
    assert filter_doc["status"] == {"$in": ["queued", "running"]}
    fields = update_doc["$set"]
    assert fields["status"] == "error"
    assert fields["decision"] == "error"
    assert fields["reason"] == "Gate run was interrupted before completion"
    assert fields["new_findings"] == []
    assert fields["scanner_errors"] == []
    assert fields["scanners_used"] == []
    assert fields["changed_files_count"] == 0
    assert fields["execution_token"] is None
    assert fields["github_pending"] is None
    assert fields["github_check_published_at"] is None
    assert fields["github_publish_token"] is None
    assert fields["github_publish_claimed_at"] is None
    env.publish.assert_awaited_once()
    published = env.publish.await_args.args[0]
    assert published.status == GateStatus.ERROR


@pytest.mark.asyncio
async def test_stale_run_without_github_trigger_does_not_publish(env):
    run = _run(
        status=GateStatus.QUEUED,
        trigger="api",
        created_at=utc_now() - timedelta(hours=2),
    )
    env.stale.return_value = [run]
    env.collection.results = [_doc(run)]

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 1
    env.publish.assert_not_awaited()


@pytest.mark.asyncio
async def test_concurrently_completed_run_is_not_overwritten(env):
    env.stale.return_value = [
        _run(status=GateStatus.RUNNING, started_at=utc_now() - timedelta(hours=2))
    ]
    env.collection.results = []

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 0
    env.publish.assert_not_awaited()


@pytest.mark.asyncio
async def test_github_checks_are_skipped_when_the_app_is_disabled(
    env, monkeypatch
):
    monkeypatch.setattr(recovery.settings, "github_app_enabled", False)
    run = _run(status=GateStatus.QUEUED, created_at=utc_now() - timedelta(hours=2))
    env.stale.return_value = [run]
    env.collection.results = [_doc(run)]

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 1
    env.publish.assert_not_awaited()
    env.terminal.assert_not_awaited()


@pytest.mark.asyncio
async def test_terminal_unpublished_run_is_republished(env):
    run = _run(
        status=GateStatus.FAILED,
        decision=GateDecision.FAIL,
        completed_at=utc_now() - timedelta(minutes=10),
        github_check_published_at=None,
    )
    env.terminal.return_value = [run]

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 1
    env.publish.assert_awaited_once_with(run)


@pytest.mark.asyncio
async def test_republish_failure_is_not_counted(env):
    run = _run(
        status=GateStatus.FAILED,
        decision=GateDecision.FAIL,
        completed_at=utc_now() - timedelta(minutes=10),
        github_check_published_at=None,
    )
    env.terminal.return_value = [run]
    env.publish.return_value = False

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 0


@pytest.mark.asyncio
async def test_newer_pending_evaluation_is_reset_and_scheduled(env, monkeypatch):
    pending = GitHubPendingEvaluation(
        base_sha=SHA_A,
        policy=GatePolicy(),
        installation_id=7,
        pr_number=3,
        event_at=utc_now(),
    )
    run = _run(
        status=GateStatus.PASSED,
        decision=GateDecision.PASS,
        completed_at=utc_now() - timedelta(minutes=10),
        github_event_at=utc_now() - timedelta(minutes=20),
        github_pending=pending,
        github_reevaluation_count=0,
        github_check_published_at=utc_now(),
    )
    updated = _run(
        status=GateStatus.QUEUED,
        github_pending=None,
        github_reevaluation_count=1,
    )
    env.terminal.return_value = [run]
    update = AsyncMock(return_value=updated)
    monkeypatch.setattr(gate_service, "update_github_run_conditional", update)

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 1
    env.schedule.assert_called_once_with("gate-1")
    env.publish.assert_not_awaited()
    filter_doc, update_doc = update.await_args.args
    assert filter_doc["gate_id"] == "gate-1"
    assert filter_doc["status"] == "passed"
    assert filter_doc["completed_at"] == run.completed_at
    assert filter_doc["github_pending.event_at"] == pending.event_at
    assert update_doc["$set"]["status"] == "queued"
    assert update_doc["$set"]["github_reevaluation_count"] == 1


@pytest.mark.asyncio
async def test_reevaluation_bound_fails_closed(env, monkeypatch):
    pending = GitHubPendingEvaluation(
        base_sha=SHA_A,
        policy=GatePolicy(),
        installation_id=7,
        pr_number=3,
        event_at=utc_now(),
    )
    run = _run(
        status=GateStatus.PASSED,
        decision=GateDecision.PASS,
        completed_at=utc_now() - timedelta(minutes=10),
        github_event_at=utc_now() - timedelta(minutes=20),
        github_pending=pending,
        github_reevaluation_count=gate_service.GITHUB_REEVALUATION_LIMIT,
        github_check_published_at=utc_now(),
    )
    failed = _run(
        status=GateStatus.ERROR,
        decision=GateDecision.ERROR,
        github_pending=None,
    )
    env.terminal.return_value = [run]
    update = AsyncMock(return_value=failed)
    monkeypatch.setattr(gate_service, "update_github_run_conditional", update)

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 1
    env.schedule.assert_not_called()
    env.publish.assert_awaited_once_with(failed)
    update_doc = update.await_args.args[1]
    assert update_doc["$set"]["status"] == "error"
    assert update_doc["$set"]["github_pending"] is None


@pytest.mark.asyncio
async def test_stale_pending_snapshot_is_cleared_without_publishing(
    env, monkeypatch
):
    event_at = utc_now() - timedelta(minutes=30)
    pending = GitHubPendingEvaluation(
        base_sha=SHA_A,
        policy=GatePolicy(),
        installation_id=7,
        pr_number=3,
        event_at=event_at,
    )
    run = _run(
        status=GateStatus.PASSED,
        decision=GateDecision.PASS,
        completed_at=utc_now() - timedelta(minutes=10),
        github_event_at=utc_now() - timedelta(minutes=20),
        github_pending=pending,
        github_check_published_at=None,
    )
    env.terminal.return_value = [run]
    update = AsyncMock(return_value=run)
    monkeypatch.setattr(gate_service, "update_github_run_conditional", update)

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 0
    env.schedule.assert_not_called()
    env.publish.assert_not_awaited()
    update_doc = update.await_args.args[1]
    assert update_doc["$set"]["github_pending"] is None


@pytest.mark.asyncio
async def test_pending_reset_race_is_skipped_without_duplicate_schedule(
    env, monkeypatch
):
    pending = GitHubPendingEvaluation(
        base_sha=SHA_A,
        policy=GatePolicy(),
        installation_id=7,
        pr_number=3,
        event_at=utc_now(),
    )
    run = _run(
        status=GateStatus.PASSED,
        decision=GateDecision.PASS,
        completed_at=utc_now() - timedelta(minutes=10),
        github_event_at=utc_now() - timedelta(minutes=20),
        github_pending=pending,
        github_reevaluation_count=0,
        github_check_published_at=utc_now(),
    )
    env.terminal.return_value = [run]
    monkeypatch.setattr(
        gate_service, "update_github_run_conditional", AsyncMock(return_value=None)
    )

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 0
    env.schedule.assert_not_called()
    env.publish.assert_not_awaited()


@pytest.mark.asyncio
async def test_non_stale_runs_are_untouched(env):
    count = await recovery.reconcile_stale_gate_runs()

    assert count == 0
    assert env.collection.calls == []
    env.publish.assert_not_awaited()


@pytest.mark.asyncio
async def test_at_most_one_hundred_stale_runs_are_processed(env):
    runs = [
        _run(
            gate_id=f"gate-{index}",
            trigger="api",
            created_by="user-1",
            status=GateStatus.QUEUED,
            created_at=utc_now() - timedelta(hours=2),
        )
        for index in range(101)
    ]
    env.stale.return_value = runs
    env.collection.results = [_doc(run) for run in runs]

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 100
    assert len(env.collection.calls) == 100
    env.stale.assert_awaited_once()
    args = env.stale.await_args.args
    assert args[1] == recovery.MAX_RECOVERY_RUNS + 1


@pytest.mark.asyncio
async def test_stale_run_without_a_check_id_publishes_a_completed_check(
    env, monkeypatch
):
    run = _run(
        status=GateStatus.RUNNING,
        started_at=utc_now() - timedelta(hours=2),
        github_check_run_id=None,
        github_check_published_at=None,
    )
    env.stale.return_value = [run]
    env.collection.results = [_doc(run)]

    class FakeClient:
        def __init__(self):
            self.created = []
            self.updated = []

        async def list_check_runs(self, *args):
            return []

        async def create_check_run(self, full_name, installation_id, payload):
            self.created.append(payload)
            return {"id": 55}

    client = FakeClient()
    monkeypatch.setattr(recovery, "publish_check_result", checks_publish(client))
    monkeypatch.setattr(
        GateRun,
        "get_motor_collection",
        classmethod(lambda cls: env.collection),
    )
    # The first claim is the stale-run update; the next is the publish claim.
    reconciled = _doc(run)
    reconciled.update(
        {
            "status": "error",
            "decision": "error",
            "completed_at": utc_now(),
            "github_check_published_at": None,
            "github_publish_token": literal(None),
            "github_publish_claimed_at": None,
        }
    )
    env.collection.results = [reconciled, reconciled, None]

    count = await recovery.reconcile_stale_gate_runs()

    assert count == 1
    assert client.created[0]["external_id"] == "gate-1"
    assert client.created[0]["status"] == "completed"
    assert client.created[0]["conclusion"] == "failure"


def checks_publish(client):
    from services.github_app import checks

    async def publish(run):
        original = checks.github_app_client
        checks.github_app_client = client
        try:
            await checks.publish_check_result(run)
        finally:
            checks.github_app_client = original
        return True

    return publish


@pytest.mark.asyncio
async def test_recovery_loop_survives_a_failed_pass(monkeypatch):
    calls = []

    async def fake_reconcile():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        raise asyncio.CancelledError

    monkeypatch.setattr(
        recovery, "reconcile_stale_gate_runs", fake_reconcile
    )
    monkeypatch.setattr(recovery.asyncio, "sleep", AsyncMock())

    with pytest.raises(asyncio.CancelledError):
        await recovery.gate_recovery_loop()

    assert len(calls) == 2


def test_pending_policy_defaults_are_stable():
    policy = GatePolicy()
    assert policy.fail_on_new == list(DEFAULT_FAIL_ON_NEW)
    assert policy.warn_on_new == list(DEFAULT_WARN_ON_NEW)
