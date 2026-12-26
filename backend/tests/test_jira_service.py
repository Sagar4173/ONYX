from tests.secret_fixtures import synthetic
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from beanie import PydanticObjectId
from pymongo.errors import DuplicateKeyError

from models.base import ScannerType, SeverityLevel
from models.integration import JiraConnection, JiraIssueLink
from services.infrastructure.encryption_service import encryption_service
from services.integrations.jira_service import (
    JiraConnectionService,
    JiraIssueInProgressError,
    JiraIssueService,
    JiraValidationError,
    build_summary,
    request_marker,
)

SITE = "https://acme.atlassian.net"


def make_connection(token=synthetic('plain', '-toke', 'n'), **overrides):
    values = {
        "user_id": "user-1",
        "site_url": SITE,
        "email": "security@example.com",
        "api_token_encrypted": encryption_service.encrypt(token),
        "default_project_key": "SEC",
        "default_issue_type": "Task",
    }
    values.update(overrides)
    return JiraConnection.model_construct(**values)


def make_finding(**overrides):
    values = {
        "id": "finding-1",
        "title": "SQL injection",
        "description": "A model completion is interpolated into SQL.",
        "severity": SeverityLevel.HIGH,
        "scanner": ScannerType.SEMGREP,
        "rule_id": "python.sqli",
        "file_path": "app/db.py",
        "line_start": 42,
        "line_end": 44,
        "cwe_id": "CWE-89",
        "cve_id": "CVE-2026-0001",
        "owasp_category": "A03:2021",
        "remediation": "Bind the value as a query parameter.",
        "references": ["https://example.com/advisory"],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


@pytest.mark.asyncio
async def test_save_encrypts_the_token(monkeypatch):
    monkeypatch.setattr(JiraConnection, "find_one", AsyncMock(return_value=None))
    monkeypatch.setattr(JiraConnection, "insert", AsyncMock())

    connection = await JiraConnectionService().save_for_user(
        "user-1",
        "https://acme.atlassian.net/",
        "security@example.com",
        "  plain-token  ",
    )

    assert connection.site_url == SITE
    assert connection.api_token_encrypted != synthetic('plain', '-toke', 'n')
    assert encryption_service.decrypt(connection.api_token_encrypted) == "plain-token"


@pytest.mark.asyncio
async def test_update_without_a_token_preserves_the_stored_one(monkeypatch):
    existing = make_connection()
    encrypted = existing.api_token_encrypted
    monkeypatch.setattr(JiraConnection, "find_one", AsyncMock(return_value=existing))
    save = AsyncMock()
    monkeypatch.setattr(JiraConnection, "save", save)

    connection = await JiraConnectionService().save_for_user(
        "user-1",
        SITE,
        "new@example.com",
        None,
        default_project_key="NEW",
        default_issue_type="Bug",
    )

    assert connection.api_token_encrypted == encrypted
    assert connection.email == "new@example.com"
    assert connection.default_project_key == "NEW"
    assert connection.default_issue_type == "Bug"
    save.assert_awaited_once()


@pytest.mark.asyncio
async def test_changing_site_requires_a_new_token(monkeypatch):
    existing = make_connection()
    monkeypatch.setattr(JiraConnection, "find_one", AsyncMock(return_value=existing))
    save = AsyncMock()
    monkeypatch.setattr(JiraConnection, "save", save)

    with pytest.raises(JiraValidationError):
        await JiraConnectionService().save_for_user(
            "user-1",
            "https://evil.example.com",
            "security@example.com",
            None,
        )

    assert existing.site_url == SITE
    save.assert_not_awaited()


@pytest.mark.asyncio
async def test_changing_site_with_a_new_token_resets_verification(monkeypatch):
    existing = make_connection()
    existing.last_verified_at = datetime.now(timezone.utc)
    existing.last_verified_status = "ok"
    monkeypatch.setattr(JiraConnection, "find_one", AsyncMock(return_value=existing))
    monkeypatch.setattr(JiraConnection, "save", AsyncMock())

    connection = await JiraConnectionService().save_for_user(
        "user-1",
        "https://new.example.com",
        "security@example.com",
        "fresh-token",
    )

    assert connection.site_url == "https://new.example.com"
    assert encryption_service.decrypt(connection.api_token_encrypted) == "fresh-token"
    assert connection.last_verified_at is None
    assert connection.last_verified_status is None


@pytest.mark.asyncio
async def test_default_change_keeps_verified_status(monkeypatch):
    existing = make_connection()
    existing.last_verified_at = datetime.now(timezone.utc)
    existing.last_verified_status = "ok"
    monkeypatch.setattr(JiraConnection, "find_one", AsyncMock(return_value=existing))
    monkeypatch.setattr(JiraConnection, "save", AsyncMock())

    connection = await JiraConnectionService().save_for_user(
        "user-1",
        SITE,
        "security@example.com",
        None,
        default_project_key="NEW",
    )

    assert connection.last_verified_status == "ok"


@pytest.mark.asyncio
async def test_concurrent_first_save_updates_the_existing_connection(monkeypatch):
    existing = make_connection()
    monkeypatch.setattr(
        JiraConnection,
        "find_one",
        AsyncMock(side_effect=[None, existing]),
    )
    monkeypatch.setattr(
        JiraConnection,
        "insert",
        AsyncMock(side_effect=DuplicateKeyError("duplicate")),
    )
    save = AsyncMock()
    monkeypatch.setattr(JiraConnection, "save", save)

    connection = await JiraConnectionService().save_for_user(
        "user-1",
        SITE,
        "security@example.com",
        "fresh-token",
    )

    assert connection is existing
    assert encryption_service.decrypt(connection.api_token_encrypted) == "fresh-token"
    save.assert_awaited_once()


@pytest.mark.asyncio
async def test_first_save_requires_a_token(monkeypatch):
    monkeypatch.setattr(JiraConnection, "find_one", AsyncMock(return_value=None))

    with pytest.raises(JiraValidationError):
        await JiraConnectionService().save_for_user(
            "user-1",
            SITE,
            "security@example.com",
            None,
        )


@pytest.mark.asyncio
async def test_invalid_email_is_rejected(monkeypatch):
    monkeypatch.setattr(JiraConnection, "find_one", AsyncMock(return_value=None))

    with pytest.raises(JiraValidationError):
        await JiraConnectionService().save_for_user(
            "user-1",
            SITE,
            "not-an-email",
            "token",
        )


@pytest.mark.asyncio
async def test_get_and_delete_are_user_scoped(monkeypatch):
    connection = make_connection()
    find = AsyncMock(return_value=connection)
    monkeypatch.setattr(JiraConnection, "find_one", find)

    service = JiraConnectionService()
    assert await service.get_for_user("user-1") is connection

    delete = AsyncMock()
    monkeypatch.setattr(JiraConnection, "delete", delete)
    assert await service.delete_for_user("user-1") is True

    monkeypatch.setattr(JiraConnection, "find_one", AsyncMock(return_value=None))
    assert await service.delete_for_user("user-1") is False


def test_describe_masks_the_token():
    connection = make_connection(token=synthetic('abcd1', '234'))
    service = JiraConnectionService()

    assert service.token(connection) == "abcd1234"
    description = service.describe(connection)
    assert description["token_hint"] == "********"
    assert "abcd1234" not in str(description)
    assert "1234" not in str(description)


def test_find_finding_searches_root_and_nested_results():
    finding = make_finding()
    report = SimpleNamespace(
        findings=[],
        scan_results=[SimpleNamespace(findings=[finding])],
    )

    assert JiraIssueService.find_finding(report, "finding-1") is finding
    assert JiraIssueService.find_finding(report, "missing") is None

    dict_finding = {"id": "finding-2", "title": "dict"}
    dict_report = SimpleNamespace(
        findings=[],
        scan_results=[{"findings": [dict_finding]}],
    )
    assert JiraIssueService.find_finding(dict_report, "finding-2") is dict_finding


def test_build_summary_uses_severity_and_truncates():
    finding = make_finding()
    assert build_summary(finding) == "[HIGH] SQL injection"
    assert build_summary(finding, "Custom") == "Custom"
    assert build_summary(make_finding(title="x" * 300)) == ("[HIGH] " + "x" * 300)[:255]


def test_build_description_contains_finding_context():
    finding = make_finding()
    report = SimpleNamespace(
        scan_id="scan-1",
        git_metadata=SimpleNamespace(
            repository_url="https://github.com/acme/repo",
            branch="main",
            commit_hash="abc123",
        ),
        findings=[finding],
        scan_results=[],
    )

    description = JiraIssueService.build_description(report, finding)

    assert "SQL injection" in description
    assert "HIGH" in description
    assert "semgrep" in description
    assert "python.sqli" in description
    assert "app/db.py:42" in description
    assert "CWE-89" in description
    assert "CVE-2026-0001" in description
    assert "A03:2021" in description
    assert "Bind the value as a query parameter." in description
    assert len(description) <= 30_000


def test_build_description_is_capped():
    finding = make_finding(description="d" * 40_000)
    report = SimpleNamespace(scan_id="scan-1", git_metadata=None, findings=[finding])

    description = JiraIssueService.build_description(report, finding)

    assert len(description) == 30_000


def _link(**overrides):
    values = {
        "id": PydanticObjectId(),
        "user_id": "user-1",
        "provider": "jira",
        "scan_id": "scan-1",
        "finding_id": "finding-1",
        "project_key": "SEC",
        "status": "created",
    }
    values.update(overrides)
    return JiraIssueLink.model_construct(**values)


def _update_query(result):
    query = MagicMock()
    query.update = AsyncMock(return_value=result)
    return query


def test_request_marker_is_deterministic_and_does_not_expose_ids():
    first = request_marker("user-1", "scan-1", "finding-1")
    second = request_marker("user-1", "scan-1", "finding-1")
    other = request_marker("user-2", "scan-1", "finding-1")

    assert first == second
    assert first != other
    assert first.startswith("onyx-")
    assert len(first) <= 255
    assert "user-1" not in first
    assert "scan-1" not in first
    assert "finding-1" not in first


@pytest.mark.asyncio
async def test_begin_issue_claims_the_slot(monkeypatch):
    insert = AsyncMock()
    monkeypatch.setattr(JiraIssueLink, "insert", insert)

    link, claimed = await JiraIssueService().begin_issue(
        user_id="user-1",
        scan_id="scan-1",
        finding_id="finding-1",
        project_key="SEC",
    )

    assert claimed is True
    assert link.status == "pending"
    assert link.issue_key is None
    insert.assert_awaited_once()


@pytest.mark.asyncio
async def test_begin_issue_returns_an_existing_completed_link(monkeypatch):
    existing = _link(issue_key="SEC-9", issue_url=f"{SITE}/browse/SEC-9")
    monkeypatch.setattr(
        JiraIssueLink,
        "insert",
        AsyncMock(side_effect=DuplicateKeyError("duplicate")),
    )
    monkeypatch.setattr(JiraIssueLink, "find_one", AsyncMock(return_value=existing))

    link, claimed = await JiraIssueService().begin_issue(
        user_id="user-1",
        scan_id="scan-1",
        finding_id="finding-1",
        project_key="SEC",
    )

    assert link is existing
    assert claimed is False


@pytest.mark.asyncio
async def test_begin_issue_rejects_a_fresh_pending_claim(monkeypatch):
    now = datetime.now(timezone.utc)
    pending = _link(
        status="pending",
        created_at=now,
        pending_expires_at=now + timedelta(minutes=2),
    )
    monkeypatch.setattr(
        JiraIssueLink,
        "insert",
        AsyncMock(side_effect=DuplicateKeyError("duplicate")),
    )
    monkeypatch.setattr(JiraIssueLink, "find_one", AsyncMock(return_value=pending))

    with pytest.raises(JiraIssueInProgressError):
        await JiraIssueService().begin_issue(
            user_id="user-1",
            scan_id="scan-1",
            finding_id="finding-1",
            project_key="SEC",
        )


@pytest.mark.asyncio
async def test_begin_issue_reclaims_a_stale_pending_claim(monkeypatch):
    now = datetime.now(timezone.utc)
    stale = _link(
        status="pending",
        created_at=now - timedelta(minutes=5),
        pending_expires_at=now - timedelta(minutes=3),
    )
    delete = AsyncMock()
    monkeypatch.setattr(JiraIssueLink, "delete", delete)
    monkeypatch.setattr(
        JiraIssueLink,
        "insert",
        AsyncMock(side_effect=[DuplicateKeyError("duplicate"), None]),
    )
    monkeypatch.setattr(JiraIssueLink, "find_one", AsyncMock(return_value=stale))

    link, claimed = await JiraIssueService().begin_issue(
        user_id="user-1",
        scan_id="scan-1",
        finding_id="finding-1",
        project_key="SEC",
    )

    assert claimed is True
    assert link.status == "pending"
    assert link.pending_expires_at is not None
    delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_begin_issue_reclaims_a_legacy_stale_claim_without_expiry(monkeypatch):
    stale = _link(
        status="pending",
        created_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        pending_expires_at=None,
    )
    delete = AsyncMock()
    monkeypatch.setattr(JiraIssueLink, "delete", delete)
    monkeypatch.setattr(
        JiraIssueLink,
        "insert",
        AsyncMock(side_effect=[DuplicateKeyError("duplicate"), None]),
    )
    monkeypatch.setattr(JiraIssueLink, "find_one", AsyncMock(return_value=stale))

    _, claimed = await JiraIssueService().begin_issue(
        user_id="user-1",
        scan_id="scan-1",
        finding_id="finding-1",
        project_key="SEC",
    )

    assert claimed is True
    delete.assert_awaited_once()


@pytest.mark.asyncio
async def test_finish_issue_completes_the_reservation(monkeypatch):
    link = _link(status="pending")
    query = _update_query(SimpleNamespace(matched_count=1))
    monkeypatch.setattr(JiraIssueLink, "find_one", MagicMock(return_value=query))

    finished = await JiraIssueService().finish_issue(
        link,
        issue_key="SEC-9",
        issue_url=f"{SITE}/browse/SEC-9",
    )

    assert finished.issue_key == "SEC-9"
    assert finished.issue_url == f"{SITE}/browse/SEC-9"
    assert finished.status == "created"
    assert finished.pending_expires_at is None
    filter_doc = JiraIssueLink.find_one.call_args.args[0]
    assert filter_doc == {
        "_id": link.id,
        "user_id": "user-1",
        "status": "pending",
    }
    update_doc = query.update.call_args.args[0]["$set"]
    assert update_doc["issue_key"] == "SEC-9"
    assert update_doc["status"] == "created"
    assert update_doc["pending_expires_at"] is None
    assert "upsert" not in query.update.call_args.kwargs


@pytest.mark.asyncio
async def test_finish_issue_does_not_resurrect_a_deleted_reservation(monkeypatch):
    link = _link(status="pending")
    query = _update_query(SimpleNamespace(matched_count=0))
    monkeypatch.setattr(JiraIssueLink, "find_one", MagicMock(return_value=query))
    monkeypatch.setattr(JiraIssueLink, "save", AsyncMock())

    finished = await JiraIssueService().finish_issue(
        link,
        issue_key="SEC-9",
        issue_url=f"{SITE}/browse/SEC-9",
    )

    assert finished is None
    JiraIssueLink.save.assert_not_awaited()


@pytest.mark.asyncio
async def test_abandon_issue_deletes_only_pending_claims(monkeypatch):
    delete = AsyncMock()
    monkeypatch.setattr(JiraIssueLink, "delete", delete)
    service = JiraIssueService()

    pending = _link(status="pending")
    await service.abandon_issue(pending)
    delete.assert_awaited_once()

    completed = _link(status="created", issue_key="SEC-9")
    await service.abandon_issue(completed)
    delete.assert_awaited_once()


def test_issue_url_preserves_context_path():
    assert (
        JiraIssueService.jira_issue_url(SITE, "SEC-12")
        == f"{SITE}/browse/SEC-12"
    )
    assert (
        JiraIssueService.jira_issue_url("https://jira.example.com/jira/", "SEC-12")
        == "https://jira.example.com/jira/browse/SEC-12"
    )


@pytest.mark.asyncio
async def test_record_verification_updates_the_connection(monkeypatch):
    connection = make_connection()
    query = _update_query(SimpleNamespace(matched_count=1))
    monkeypatch.setattr(JiraConnection, "find_one", MagicMock(return_value=query))
    save = AsyncMock()
    insert = AsyncMock()
    monkeypatch.setattr(JiraConnection, "save", save)
    monkeypatch.setattr(JiraConnection, "insert", insert)

    await JiraConnectionService().record_verification(connection, "ok")

    assert connection.last_verified_status == "ok"
    assert connection.last_verified_at is not None
    JiraConnection.find_one.assert_called_once_with(
        {"_id": connection.id, "user_id": connection.user_id}
    )
    update_doc = query.update.call_args.args[0]["$set"]
    assert update_doc["last_verified_status"] == "ok"
    assert "last_verified_at" in update_doc
    assert "upsert" not in query.update.call_args.kwargs
    save.assert_not_awaited()
    insert.assert_not_awaited()


@pytest.mark.asyncio
async def test_record_verification_cannot_resurrect_a_deleted_connection(monkeypatch):
    connection = make_connection()
    query = _update_query(SimpleNamespace(matched_count=0))
    monkeypatch.setattr(JiraConnection, "find_one", MagicMock(return_value=query))
    save = AsyncMock()
    insert = AsyncMock()
    monkeypatch.setattr(JiraConnection, "save", save)
    monkeypatch.setattr(JiraConnection, "insert", insert)

    await JiraConnectionService().record_verification(connection, "failed")

    save.assert_not_awaited()
    insert.assert_not_awaited()


@pytest.mark.asyncio
async def test_list_links_is_user_and_finding_scoped(monkeypatch):
    link = JiraIssueLink.model_construct(
        user_id="user-1",
        scan_id="scan-1",
        finding_id="finding-1",
        project_key="SEC",
        issue_key="SEC-9",
        issue_url=f"{SITE}/browse/SEC-9",
    )
    query = MagicMock()
    query.sort.return_value = query
    query.to_list = AsyncMock(return_value=[link])
    monkeypatch.setattr(JiraIssueLink, "find", MagicMock(return_value=query))

    links = await JiraIssueService().list_links("user-1", "scan-1", "finding-1")

    assert links == [link]
    query.sort.assert_called_once_with("-created_at")
