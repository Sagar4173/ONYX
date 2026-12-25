"""Route-level access control and response wiring for secret history."""
from tests.secret_fixtures import synthetic

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app import app
from models.secret_history import SecretResponseStatus
from models.user import UserRole
from routes import secret_history as route_module
from routes.dependencies import get_current_user

PROJECT_ID = "64b7f1a2c3d4e5f6a7b8c9d0"
RECORD_ID = "64b7f1a2c3d4e5f6a7b8c9d1"


def _user(role=UserRole.DEVELOPER, user_id="user-1"):
    return SimpleNamespace(
        id=user_id,
        username="tester",
        full_name="Test User",
        email="tester@example.com",
        role=role,
    )


def _project(owner_id="owner-1"):
    return SimpleNamespace(id=PROJECT_ID, owner_id=owner_id, name="repo")


def _record():
    return SimpleNamespace(
        id=RECORD_ID,
        secret_type=synthetic("AWS", " Access Key"),
        rule_id="SECRET_AWS",
        file_path="config.py",
    )


def _response(status=SecretResponseStatus.CONFIRMED):
    return SimpleNamespace(
        status=status,
        owner="Platform team",
        note="Rotated in IAM",
        reference="https://example.com/evidence",
    )


def _client(user):
    app.dependency_overrides.clear()
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def mock_services(monkeypatch):
    project = _project()
    monkeypatch.setattr(
        route_module.Project, "get", AsyncMock(return_value=project)
    )
    monkeypatch.setattr(
        route_module.project_service, "user_has_access", AsyncMock(return_value=True)
    )
    monkeypatch.setattr(
        route_module.secret_history_service,
        "get_record",
        AsyncMock(return_value=_record()),
    )
    monkeypatch.setattr(
        route_module.secret_history_service,
        "resolve_record_project",
        AsyncMock(return_value=project),
    )
    monkeypatch.setattr(
        route_module.secret_history_service,
        "serialize_record",
        lambda record, response: {"id": str(record.id), "response_status": "x"},
    )
    monkeypatch.setattr(
        route_module.secret_history_service,
        "get_secret_history",
        AsyncMock(return_value={"total": 0, "records": []}),
    )
    monkeypatch.setattr(
        route_module.secret_history_service,
        "get_summary",
        AsyncMock(return_value={"total": 0}),
    )
    monkeypatch.setattr(
        route_module.secret_history_service,
        "get_trends",
        AsyncMock(return_value=[]),
    )
    monkeypatch.setattr(
        route_module.response_service,
        "get_for_record",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        route_module.response_service,
        "record_response",
        AsyncMock(return_value=_response()),
    )
    monkeypatch.setattr(
        route_module.response_service,
        "serialize",
        lambda response, include_events=False: {
            "status": response.status.value,
            "events": [] if include_events else None,
        },
    )
    monkeypatch.setattr(
        route_module.response_service,
        "default_payload",
        lambda record_id: {"secret_record_id": record_id, "status": "needs_review"},
    )
    return project


def test_list_requires_accessible_project(mock_services, monkeypatch):
    client = _client(_user())
    monkeypatch.setattr(
        route_module.project_service, "user_has_access", AsyncMock(return_value=False)
    )

    response = client.get("/api/secret-history", params={"project_id": PROJECT_ID})

    assert response.status_code == 404
    route_module.secret_history_service.get_secret_history.assert_not_called()


def test_list_passes_project_and_filters(mock_services, monkeypatch):
    client = _client(_user())
    monkeypatch.setattr(
        route_module.secret_history_service,
        "get_secret_history",
        AsyncMock(return_value={"total": 0, "records": []}),
    )

    response = client.get(
        "/api/secret-history",
        params={
            "project_id": PROJECT_ID,
            "limit": 10,
            "offset": 5,
            "status": "active",
            "response_status": "confirmed",
        },
    )

    assert response.status_code == 200
    kwargs = route_module.secret_history_service.get_secret_history.await_args.kwargs
    assert kwargs["project"] is mock_services
    assert kwargs["limit"] == 10
    assert kwargs["offset"] == 5
    assert kwargs["status"] == "active"
    assert kwargs["response_status"] == SecretResponseStatus.CONFIRMED


def test_summary_and_trends_are_project_scoped(mock_services, monkeypatch):
    client = _client(_user())
    monkeypatch.setattr(
        route_module.secret_history_service,
        "get_summary",
        AsyncMock(return_value={"total": 1}),
    )
    monkeypatch.setattr(
        route_module.secret_history_service,
        "get_trends",
        AsyncMock(return_value=[]),
    )

    summary = client.get(
        "/api/secret-history/summary", params={"project_id": PROJECT_ID}
    )
    trends = client.get(
        "/api/secret-history/trends", params={"project_id": PROJECT_ID}
    )

    assert summary.status_code == 200
    assert trends.status_code == 200
    route_module.secret_history_service.get_summary.assert_awaited_once_with(
        mock_services
    )
    route_module.secret_history_service.get_trends.assert_awaited_once_with(
        mock_services, limit=30
    )


def test_detail_hides_unresolvable_record(mock_services, monkeypatch):
    client = _client(_user())
    monkeypatch.setattr(
        route_module.secret_history_service,
        "resolve_record_project",
        AsyncMock(return_value=None),
    )

    response = client.get(f"/api/secret-history/{RECORD_ID}")

    assert response.status_code == 404


def test_detail_returns_read_only_for_team_member(mock_services):
    client = _client(_user())

    response = client.get(f"/api/secret-history/{RECORD_ID}")

    assert response.status_code == 200
    assert response.json()["can_respond"] is False
    assert response.json()["guidance"]["id"] == "aws"
    assert response.json()["guidance"]["disclaimer"]


def test_detail_allows_owner_to_respond(mock_services):
    client = _client(_user(user_id="owner-1"))

    response = client.get(f"/api/secret-history/{RECORD_ID}")

    assert response.status_code == 200
    assert response.json()["can_respond"] is True


def test_response_patch_denies_read_only_member(mock_services):
    client = _client(_user())

    response = client.patch(
        f"/api/secret-history/{RECORD_ID}/response",
        json={"status": "confirmed"},
    )

    assert response.status_code == 403
    route_module.response_service.record_response.assert_not_called()


def test_response_patch_records_and_audits(mock_services, monkeypatch):
    client = _client(_user(user_id="owner-1"))
    monkeypatch.setattr(
        route_module.response_service,
        "record_response",
        AsyncMock(return_value=_response()),
    )
    audit = AsyncMock()
    monkeypatch.setattr(route_module, "_audit_response", audit)

    response = client.patch(
        f"/api/secret-history/{RECORD_ID}/response",
        json={
            "status": "confirmed",
            "note": "Confirmed by platform team",
            "reference": "https://example.com/evidence",
            "owner": "Platform team",
        },
    )

    assert response.status_code == 200
    kwargs = route_module.response_service.record_response.await_args.kwargs
    assert kwargs["project_id"] == PROJECT_ID
    assert kwargs["status"] == SecretResponseStatus.CONFIRMED
    assert kwargs["note"] == "Confirmed by platform team"
    assert kwargs["reference"] == "https://example.com/evidence"
    assert kwargs["owner"] == "Platform team"
    audit.assert_awaited_once()
    audit_kwargs = audit.await_args.kwargs
    assert audit_kwargs["from_status"] == SecretResponseStatus.NEEDS_REVIEW
    assert audit_kwargs["to_status"] == SecretResponseStatus.CONFIRMED


def test_response_patch_rejects_unknown_status(mock_services):
    client = _client(_user(user_id="owner-1"))

    response = client.patch(
        f"/api/secret-history/{RECORD_ID}/response",
        json={"status": "done"},
    )

    assert response.status_code == 422


def test_manual_detection_status_patch_is_retired(mock_services):
    client = _client(_user(role=UserRole.SECURITY_MANAGER))

    response = client.patch(
        f"/api/secret-history/{RECORD_ID}",
        params={"status": "resolved"},
    )

    assert response.status_code == 405
