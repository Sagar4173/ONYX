from tests.secret_fixtures import synthetic
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app import app
from models.base import ScannerType, SeverityLevel
from models.integration import JiraConnection, JiraIssueLink
from models.user import User, UserRole
from routes.dependencies import get_current_user
from services.infrastructure.encryption_service import encryption_service
from services.integrations.jira_client import (
    JiraAuthError,
    JiraIdentity,
    JiraIssue,
    JiraRequestError,
)
from services.integrations.jira_service import (
    JiraConnectionService,
    JiraIssueInProgressError,
    JiraIssueService,
)
from services.integrations.jira_url import JiraUrlError
from utils.rate_limit import limiter

SITE = "https://acme.atlassian.net"


def make_connection(token=synthetic('plain', '-toke', 'n'), **overrides):
    values = {
        "user_id": "user-1",
        "site_url": SITE,
        "email": "security@example.com",
        "api_token_encrypted": encryption_service.encrypt(token),
        "default_project_key": "SEC",
        "default_issue_type": "Task",
        "last_verified_at": None,
        "last_verified_status": None,
    }
    values.update(overrides)
    return JiraConnection.model_construct(**values)


def make_finding(**overrides):
    values = {
        "id": "finding-1",
        "title": "SQL injection",
        "description": "Model output is interpolated into SQL.",
        "severity": SeverityLevel.HIGH,
        "scanner": ScannerType.SEMGREP,
        "rule_id": "python.sqli",
        "file_path": "app/db.py",
        "line_start": 42,
        "line_end": None,
        "cwe_id": None,
        "cve_id": None,
        "owasp_category": None,
        "remediation": None,
        "references": [],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_report(finding=None):
    finding = finding or make_finding()
    return SimpleNamespace(
        scan_id="scan-1",
        git_metadata=None,
        findings=[finding],
        scan_results=[],
    )


def make_link():
    return JiraIssueLink.model_construct(
        user_id="user-1",
        provider="jira",
        scan_id="scan-1",
        finding_id="finding-1",
        project_key="SEC",
        issue_key="SEC-9",
        issue_url=f"{SITE}/browse/SEC-9",
    )


def _setup_client(user_id="user-1"):
    app.dependency_overrides.clear()
    user = MagicMock(spec=User)
    user.id = user_id
    user.role = UserRole.DEVELOPER
    user.username = "tester"

    async def override():
        return user

    app.dependency_overrides[get_current_user] = override
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture
def services():
    connection_service = MagicMock()
    issue_service = MagicMock()
    issue_service.delete_links_for_user = AsyncMock(return_value=0)
    audit = AsyncMock()
    with patch(
        "routes.integrations._connection_service",
        return_value=connection_service,
    ), patch(
        "routes.integrations._issue_service",
        return_value=issue_service,
    ), patch(
        "routes.integrations._audit",
        audit,
    ):
        yield connection_service, issue_service, audit


def test_unauthenticated_request_is_rejected():
    app.dependency_overrides.clear()
    response = TestClient(app).get("/api/integrations/jira")

    assert response.status_code in (401, 403)


def test_get_reports_disconnected(services):
    connection_service, _, _ = services
    connection_service.get_for_user = AsyncMock(return_value=None)

    response = _setup_client().get("/api/integrations/jira")

    assert response.status_code == 200
    assert response.json() == {"connected": False}


def test_get_masks_the_token(services):
    connection_service, _, _ = services
    connection = make_connection()
    connection_service.get_for_user = AsyncMock(return_value=connection)
    connection_service.describe = JiraConnectionService().describe

    response = _setup_client().get("/api/integrations/jira")

    assert response.status_code == 200
    body = response.json()
    assert body["connected"] is True
    assert body["site_url"] == SITE
    assert body["token_hint"] == "********"
    assert "plain-token" not in response.text


def test_put_saves_a_valid_connection(services):
    connection_service, _, audit = services
    connection = make_connection()
    connection_service.save_for_user = AsyncMock(return_value=connection)
    connection_service.describe = JiraConnectionService().describe

    with patch("routes.integrations.ensure_public_jira_host") as ensure:
        response = _setup_client().put(
            "/api/integrations/jira",
            json={
                "site_url": SITE,
                "email": "security@example.com",
                "api_token": synthetic('plain', '-toke', 'n'),
                "default_project_key": "SEC",
            },
        )

    assert response.status_code == 200
    assert response.json()["connected"] is True
    ensure.assert_called_once_with(SITE)
    connection_service.save_for_user.assert_awaited_once()
    assert "plain-token" not in response.text
    assert audit.await_count == 1


def test_put_rejects_non_https(services):
    connection_service, _, _ = services
    connection_service.save_for_user = AsyncMock()

    response = _setup_client().put(
        "/api/integrations/jira",
        json={
            "site_url": "http://acme.atlassian.net",
            "email": "security@example.com",
            "api_token": synthetic('plain', '-toke', 'n'),
        },
    )

    assert response.status_code == 422
    connection_service.save_for_user.assert_not_awaited()


def test_put_rejects_private_resolution(services):
    with patch(
        "routes.integrations.ensure_public_jira_host",
        side_effect=JiraUrlError("Jira site URL must resolve to a public address"),
    ):
        response = _setup_client().put(
            "/api/integrations/jira",
            json={
                "site_url": SITE,
                "email": "security@example.com",
                "api_token": synthetic('plain', '-toke', 'n'),
            },
        )

    assert response.status_code == 422


def test_put_maps_a_dns_timeout_to_a_validation_error(services):
    connection_service, _, _ = services
    connection_service.save_for_user = AsyncMock()

    with patch(
        "routes.integrations.ensure_public_jira_host",
        side_effect=TimeoutError,
    ):
        response = _setup_client().put(
            "/api/integrations/jira",
            json={
                "site_url": SITE,
                "email": "security@example.com",
                "api_token": synthetic('plain', '-toke', 'n'),
            },
        )

    assert response.status_code == 422
    assert "public address" in response.json()["detail"]
    connection_service.save_for_user.assert_not_awaited()


def test_delete_is_idempotent(services):
    connection_service, issue_service, audit = services
    connection_service.delete_for_user = AsyncMock(return_value=False)

    response = _setup_client().delete("/api/integrations/jira")

    assert response.status_code == 204
    issue_service.delete_links_for_user.assert_awaited_once_with("user-1")
    audit.assert_not_awaited()


def test_delete_removes_links_and_audits(services):
    connection_service, issue_service, audit = services
    connection_service.delete_for_user = AsyncMock(return_value=True)
    issue_service.delete_links_for_user = AsyncMock(return_value=2)

    response = _setup_client().delete("/api/integrations/jira")

    assert response.status_code == 204
    assert audit.await_args.args[5] == {"links_deleted": 2}


def test_connection_test_returns_identity(services):
    connection_service, _, _ = services
    connection = make_connection()
    connection_service.get_for_user = AsyncMock(return_value=connection)
    connection_service.token = MagicMock(return_value="plain-token")
    connection_service.record_verification = AsyncMock()
    client = MagicMock()
    client.test_connection = AsyncMock(
        return_value=JiraIdentity(
            account_id="acc-1",
            display_name="Security Bot",
            email="security@example.com",
        )
    )

    with patch("routes.integrations.JiraClient", return_value=client) as client_class:
        response = _setup_client().post("/api/integrations/jira/test")

    assert response.status_code == 200
    assert response.json()["display_name"] == "Security Bot"
    assert "plain-token" not in response.text
    client_class.assert_called_once_with(SITE, "security@example.com", "plain-token")
    connection_service.record_verification.assert_awaited_once_with(connection, "ok")


def test_connection_test_maps_auth_failure_without_leaking(services):
    connection_service, _, _ = services
    connection = make_connection()
    connection_service.get_for_user = AsyncMock(return_value=connection)
    connection_service.token = MagicMock(return_value="plain-token")
    connection_service.record_verification = AsyncMock()
    client = MagicMock()
    client.test_connection = AsyncMock(
        side_effect=JiraAuthError("Jira rejected the credentials")
    )

    with patch("routes.integrations.JiraClient", return_value=client):
        response = _setup_client().post("/api/integrations/jira/test")

    assert response.status_code == 400
    assert "plain-token" not in response.text
    connection_service.record_verification.assert_awaited_once_with(connection, "failed")


def test_connection_test_maps_request_failure(services):
    connection_service, _, _ = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())
    connection_service.token = MagicMock(return_value="plain-token")
    connection_service.record_verification = AsyncMock()
    client = MagicMock()
    client.test_connection = AsyncMock(
        side_effect=JiraRequestError("Jira request timed out")
    )

    with patch("routes.integrations.JiraClient", return_value=client):
        response = _setup_client().post("/api/integrations/jira/test")

    assert response.status_code == 502
    assert "timed out" in response.json()["detail"]


def test_connection_test_maps_a_stored_connection_failure(services):
    connection_service, _, _ = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())
    connection_service.token = MagicMock(side_effect=RuntimeError("cannot decrypt"))
    connection_service.record_verification = AsyncMock()

    response = _setup_client().post("/api/integrations/jira/test")

    assert response.status_code == 400
    assert "reconnect" in response.json()["detail"].lower()
    assert "cannot decrypt" not in response.text
    connection_service.record_verification.assert_awaited_once_with(
        connection_service.get_for_user.return_value,
        "failed",
    )


def _issue_payload(**overrides):
    payload = {
        "scan_id": "scan-1",
        "finding_id": "finding-1",
    }
    payload.update(overrides)
    return payload


def make_client(*, found=None, issue=None, find_error=None, create_error=None):
    client = MagicMock()
    client.find_issue_by_label = AsyncMock(
        return_value=found,
        side_effect=find_error,
    )
    if create_error is not None:
        client.create_issue = AsyncMock(side_effect=create_error)
    else:
        client.create_issue = AsyncMock(
            return_value=issue
            or JiraIssue(key="SEC-9", url=f"{SITE}/browse/SEC-9")
        )
    return client


def test_create_issue_is_approval_gated_and_returns_the_key(services):
    connection_service, issue_service, audit = services
    connection = make_connection()
    report = make_report()
    link = make_link()

    connection_service.get_for_user = AsyncMock(return_value=connection)
    connection_service.token = MagicMock(return_value="plain-token")
    issue_service.find_finding = JiraIssueService.find_finding
    issue_service.build_description = JiraIssueService.build_description
    issue_service.begin_issue = AsyncMock(return_value=(link, True))
    issue_service.finish_issue = AsyncMock(return_value=link)
    client = make_client()

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=report),
    ), patch("routes.integrations.JiraClient", return_value=client):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "issue_key": "SEC-9",
        "issue_url": f"{SITE}/browse/SEC-9",
        "created": True,
    }
    client.find_issue_by_label.assert_awaited_once()
    marker = client.find_issue_by_label.await_args.args[0]
    assert marker.startswith("onyx-")
    assert "finding-1" not in marker
    client.create_issue.assert_awaited_once()
    kwargs = client.create_issue.await_args.kwargs
    assert kwargs["project_key"] == "SEC"
    assert kwargs["issue_type"] == "Task"
    assert kwargs["summary"] == "[HIGH] SQL injection"
    assert kwargs["labels"] == [marker]
    assert "Model output is interpolated into SQL." in kwargs["description"]
    issue_service.begin_issue.assert_awaited_once_with(
        user_id="user-1",
        scan_id="scan-1",
        finding_id="finding-1",
        project_key="SEC",
    )
    issue_service.finish_issue.assert_awaited_once()
    assert audit.await_count == 1


def test_create_issue_returns_404_for_inaccessible_report(services):
    connection_service, issue_service, _ = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=None),
    ):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 404
    issue_service.find_finding.assert_not_called()


def test_create_issue_returns_404_for_missing_finding(services):
    connection_service, issue_service, _ = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())
    issue_service.find_finding = MagicMock(return_value=None)

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 404


def test_create_issue_returns_409_without_a_connection(services):
    connection_service, issue_service, _ = services
    connection_service.get_for_user = AsyncMock(return_value=None)
    issue_service.find_finding = JiraIssueService.find_finding

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 409


def test_create_issue_requires_a_project_key(services):
    connection_service, issue_service, _ = services
    connection_service.get_for_user = AsyncMock(
        return_value=make_connection(default_project_key=None)
    )
    issue_service.find_finding = JiraIssueService.find_finding

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 422


def test_create_issue_is_idempotent(services):
    connection_service, issue_service, _ = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())
    issue_service.find_finding = JiraIssueService.find_finding
    issue_service.begin_issue = AsyncMock(return_value=(make_link(), False))
    client = MagicMock()

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ), patch("routes.integrations.JiraClient", return_value=client):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 200
    assert response.json()["created"] is False
    assert response.json()["issue_key"] == "SEC-9"
    client.create_issue.assert_not_called()
    issue_service.finish_issue.assert_not_called()


def test_create_issue_rejects_a_concurrent_claim(services):
    connection_service, issue_service, _ = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())
    issue_service.find_finding = JiraIssueService.find_finding
    issue_service.begin_issue = AsyncMock(
        side_effect=JiraIssueInProgressError("already in progress")
    )

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 409


def test_create_issue_releases_the_claim_on_failure(services):
    connection_service, issue_service, _ = services
    connection = make_connection()
    connection_service.get_for_user = AsyncMock(return_value=connection)
    connection_service.token = MagicMock(return_value="plain-token")
    issue_service.find_finding = JiraIssueService.find_finding
    issue_service.build_description = JiraIssueService.build_description
    issue_service.begin_issue = AsyncMock(return_value=(make_link(), True))
    issue_service.abandon_issue = AsyncMock()
    client = make_client(create_error=JiraAuthError("bad credentials"))

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ), patch("routes.integrations.JiraClient", return_value=client):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 400
    issue_service.abandon_issue.assert_awaited_once()
    issue_service.finish_issue.assert_not_called()


def test_create_issue_maps_auth_failure_during_reconciliation(services):
    connection_service, issue_service, _ = services
    connection = make_connection()
    connection_service.get_for_user = AsyncMock(return_value=connection)
    connection_service.token = MagicMock(return_value="plain-token")
    issue_service.find_finding = JiraIssueService.find_finding
    issue_service.build_description = JiraIssueService.build_description
    issue_service.begin_issue = AsyncMock(return_value=(make_link(), True))
    issue_service.abandon_issue = AsyncMock()
    client = make_client(
        find_error=JiraAuthError("Jira rejected the credentials")
    )

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ), patch("routes.integrations.JiraClient", return_value=client):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 400
    assert "plain-token" not in response.text
    issue_service.abandon_issue.assert_awaited_once()
    client.create_issue.assert_not_called()


def test_create_issue_preserves_a_jira_404(services):
    connection_service, issue_service, _ = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())
    connection_service.token = MagicMock(return_value="plain-token")
    issue_service.find_finding = JiraIssueService.find_finding
    issue_service.build_description = JiraIssueService.build_description
    issue_service.begin_issue = AsyncMock(return_value=(make_link(), True))
    issue_service.abandon_issue = AsyncMock()
    client = make_client(
        create_error=JiraRequestError("project does not exist", status_code=404)
    )

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ), patch("routes.integrations.JiraClient", return_value=client):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 404
    assert "project does not exist" in response.json()["detail"]
    issue_service.abandon_issue.assert_awaited_once()


def test_create_issue_keeps_the_claim_when_the_outcome_is_unknown(services):
    connection_service, issue_service, _ = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())
    connection_service.token = MagicMock(return_value="plain-token")
    issue_service.find_finding = JiraIssueService.find_finding
    issue_service.build_description = JiraIssueService.build_description
    issue_service.begin_issue = AsyncMock(return_value=(make_link(), True))
    issue_service.abandon_issue = AsyncMock()
    client = make_client(
        create_error=JiraRequestError("Jira request timed out")
    )

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ), patch("routes.integrations.JiraClient", return_value=client):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 502
    issue_service.abandon_issue.assert_not_awaited()
    issue_service.finish_issue.assert_not_called()


def test_create_issue_releases_the_claim_when_the_request_was_not_sent(services):
    connection_service, issue_service, _ = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())
    connection_service.token = MagicMock(return_value="plain-token")
    issue_service.find_finding = JiraIssueService.find_finding
    issue_service.build_description = JiraIssueService.build_description
    issue_service.begin_issue = AsyncMock(return_value=(make_link(), True))
    issue_service.abandon_issue = AsyncMock()
    client = make_client(
        create_error=JiraRequestError(
            "Could not reach Jira",
            request_sent=False,
        )
    )

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ), patch("routes.integrations.JiraClient", return_value=client):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 502
    issue_service.abandon_issue.assert_awaited_once()


def test_create_issue_links_an_issue_found_by_its_marker(services):
    connection_service, issue_service, audit = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())
    connection_service.token = MagicMock(return_value="plain-token")
    issue_service.find_finding = JiraIssueService.find_finding
    issue_service.build_description = JiraIssueService.build_description
    link = make_link()
    issue_service.begin_issue = AsyncMock(return_value=(link, True))
    issue_service.finish_issue = AsyncMock(return_value=link)
    existing = JiraIssue(key="SEC-7", url=f"{SITE}/browse/SEC-7")
    client = make_client(found=existing)

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ), patch("routes.integrations.JiraClient", return_value=client):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 200
    assert response.json() == {
        "issue_key": "SEC-9",
        "issue_url": f"{SITE}/browse/SEC-9",
        "created": False,
    }
    client.create_issue.assert_not_called()
    issue_service.finish_issue.assert_awaited_once_with(
        link,
        issue_key="SEC-7",
        issue_url=f"{SITE}/browse/SEC-7",
    )
    assert audit.await_args.args[4] == "jira.issue.linked"


def test_create_issue_reports_a_link_that_could_not_be_saved(services):
    connection_service, issue_service, audit = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())
    connection_service.token = MagicMock(return_value="plain-token")
    issue_service.find_finding = JiraIssueService.find_finding
    issue_service.build_description = JiraIssueService.build_description
    issue_service.begin_issue = AsyncMock(return_value=(make_link(), True))
    issue_service.finish_issue = AsyncMock(return_value=None)
    client = make_client()

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ), patch("routes.integrations.JiraClient", return_value=client):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 502
    assert "could not save the link" in response.json()["detail"]
    audit.assert_not_awaited()


def test_create_issue_maps_a_stored_connection_failure(services):
    connection_service, issue_service, _ = services
    connection_service.get_for_user = AsyncMock(return_value=make_connection())
    connection_service.token = MagicMock(side_effect=RuntimeError("cannot decrypt"))
    issue_service.find_finding = JiraIssueService.find_finding
    issue_service.begin_issue = AsyncMock(return_value=(make_link(), True))
    issue_service.abandon_issue = AsyncMock()

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ):
        response = _setup_client().post(
            "/api/integrations/jira/issues",
            json=_issue_payload(),
        )

    assert response.status_code == 400
    assert "reconnect" in response.json()["detail"].lower()
    assert "cannot decrypt" not in response.text
    issue_service.abandon_issue.assert_awaited_once()


def test_list_issues_is_scoped_to_the_current_user(services):
    _, issue_service, _ = services
    issue_service.list_links = AsyncMock(return_value=[make_link()])

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ):
        response = _setup_client().get(
            "/api/integrations/jira/issues",
            params={"scan_id": "scan-1", "finding_id": "finding-1"},
        )

    assert response.status_code == 200
    assert response.json()["issues"][0]["issue_key"] == "SEC-9"
    issue_service.list_links.assert_awaited_once_with("user-1", "scan-1", "finding-1")


def test_list_issues_serializes_naive_timestamps_as_utc(services):
    _, issue_service, _ = services
    link = make_link()
    link.created_at = datetime(2026, 1, 2, 3, 4, 5)
    issue_service.list_links = AsyncMock(return_value=[link])

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=make_report()),
    ):
        response = _setup_client().get(
            "/api/integrations/jira/issues",
            params={"scan_id": "scan-1", "finding_id": "finding-1"},
        )

    assert response.status_code == 200
    assert (
        response.json()["issues"][0]["created_at"]
        == "2026-01-02T03:04:05+00:00"
    )


def test_list_issues_rejects_an_inaccessible_report(services):
    _, issue_service, _ = services

    with patch(
        "routes.integrations.get_accessible_scan_report",
        AsyncMock(return_value=None),
    ):
        response = _setup_client().get(
            "/api/integrations/jira/issues",
            params={"scan_id": "scan-1", "finding_id": "finding-1"},
        )

    assert response.status_code == 404
    issue_service.list_links.assert_not_called()
