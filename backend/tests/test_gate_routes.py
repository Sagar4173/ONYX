"""Tests for the PR gate API routes."""
from unittest.mock import AsyncMock, MagicMock

import pytest

from database import require_beanie
from models.gate import GateDecision, GateRun, GateStatus
from routes.dependencies import get_current_user
from services.gate import service as gate_service

SHA_A = "a" * 40
SHA_B = "b" * 40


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


def _payload(**overrides):
    values = {
        "repository_url": "https://github.com/acme/app",
        "base_sha": SHA_A,
        "head_sha": SHA_B,
    }
    values.update(overrides)
    return values


@pytest.fixture
def client(test_app):
    user = MagicMock()
    user.id = "user-1"

    async def _override():
        return user

    test_app.app.dependency_overrides[get_current_user] = _override
    test_app.app.dependency_overrides[require_beanie] = lambda: None
    yield test_app
    test_app.app.dependency_overrides.clear()


def _fake_create_task(scheduled):
    def create_task(coro):
        scheduled.append(coro)
        coro.close()
        return MagicMock()

    return create_task


def test_create_returns_202_and_schedules_execution(client, monkeypatch):
    run = _run()
    execute = AsyncMock()
    scheduled = []
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.create_or_reset_run",
        AsyncMock(return_value=(run, False)),
    )
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.execute_gate_run", execute
    )
    monkeypatch.setattr(
        "routes.ci_gate.asyncio.create_task", _fake_create_task(scheduled)
    )

    response = client.post("/api/ci/gate", json=_payload())

    assert response.status_code == 202
    body = response.json()
    assert body["gate_id"] == "gate-1"
    assert body["status"] == "queued"
    assert body["reused"] is False
    assert len(scheduled) == 1
    execute.assert_called_once_with("gate-1")


def test_reused_run_returns_200_without_scheduling(client, monkeypatch):
    run = _run(status=GateStatus.PASSED, decision=GateDecision.PASS)
    execute = AsyncMock()
    scheduled = []
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.create_or_reset_run",
        AsyncMock(return_value=(run, True)),
    )
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.execute_gate_run", execute
    )
    monkeypatch.setattr(
        "routes.ci_gate.asyncio.create_task", _fake_create_task(scheduled)
    )

    response = client.post("/api/ci/gate", json=_payload())

    assert response.status_code == 200
    assert response.json()["reused"] is True
    assert scheduled == []
    execute.assert_not_called()


@pytest.mark.parametrize(
    ("error", "expected_status"),
    [
        (gate_service.GateProjectNotFound("missing"), 404),
        (gate_service.GatePermissionDenied("denied"), 403),
        (gate_service.GateValidationError("bad url"), 400),
    ],
)
def test_create_maps_expected_errors(
    client, monkeypatch, error, expected_status
):
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.create_or_reset_run",
        AsyncMock(side_effect=error),
    )

    response = client.post("/api/ci/gate", json=_payload())

    assert response.status_code == expected_status


def test_create_rejects_invalid_sha_with_400(client):
    response = client.post("/api/ci/gate", json=_payload(base_sha="abc"))
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid gate request"


def test_create_rejects_identical_shas_with_400(client):
    response = client.post(
        "/api/ci/gate", json=_payload(base_sha=SHA_A, head_sha=SHA_A)
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid gate request"


def test_gate_disabled_returns_503(client, monkeypatch):
    monkeypatch.setattr("routes.ci_gate.settings.gate_enabled", False)

    response = client.post("/api/ci/gate", json=_payload())

    assert response.status_code == 503


def test_database_unavailable_returns_503(test_app, monkeypatch):
    monkeypatch.setattr("database.beanie_initialized", False)
    user = MagicMock()
    user.id = "user-1"

    async def _override():
        return user

    test_app.app.dependency_overrides[get_current_user] = _override

    response = test_app.post("/api/ci/gate", json=_payload())

    assert response.status_code == 503


def test_get_returns_the_run(client, monkeypatch):
    run = _run(
        status=GateStatus.PASSED,
        decision=GateDecision.PASS,
        head_repository_url="https://github.com/fork/app",
    )
    get_run = AsyncMock(return_value=run)
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.get_run_for_user", get_run
    )

    response = client.get("/api/ci/gate/gate-1")

    assert response.status_code == 200
    assert response.json()["gate_id"] == "gate-1"
    assert (
        response.json()["head_repository_url"]
        == "https://github.com/fork/app"
    )
    get_run.assert_awaited_once_with("gate-1", "user-1")


def test_get_hidden_run_returns_404(client, monkeypatch):
    monkeypatch.setattr(
        "routes.ci_gate.gate_service.get_run_for_user",
        AsyncMock(side_effect=gate_service.GateNotFound("gate-1")),
    )

    response = client.get("/api/ci/gate/gate-1")

    assert response.status_code == 404
    assert response.json()["detail"] == "Gate run not found"
