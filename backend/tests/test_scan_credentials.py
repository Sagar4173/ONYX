from tests.secret_fixtures import synthetic
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import app
from config import settings
from models.report import GitMetadata, ScanStatus
from models.user import User
from routes.dependencies import get_current_user
from routes.webhook import scan_operations
from routes.webhook.schemas import ScanRequest
from services.infrastructure.repository_credentials import (
    INVALID_STORED_TOKEN_MESSAGE,
    RepositoryCredentialError,
    ResolvedCredential,
)
from utils.rate_limit import limiter

SCAN_CREDENTIAL_ERROR = "GitHub reconnection or project token required"


@pytest.fixture(autouse=True)
def _clear_overrides_and_limit():
    limiter.reset()
    yield
    app.dependency_overrides.clear()
    limiter.reset()


def _scan_request(**overrides):
    values = {
        "repository_url": "https://github.com/acme/app.git",
        "branch": "main",
        "project_id": "project-1",
        "scan_types": ["sast"],
    }
    values.update(overrides)
    return ScanRequest(**values)


def _git_metadata():
    return GitMetadata(
        repository_url="https://github.com/acme/app.git",
        branch="main",
        commit_hash="pending",
        commit_message="Manual scan initiated",
        commit_author="Manual Scan",
        event_type="manual_scan",
    )


def _project():
    return SimpleNamespace(
        id="project-1",
        owner_id="owner-1",
        repository=SimpleNamespace(
            url="https://github.com/acme/app.git", access_token=None
        ),
    )


class TestResolveScanCredential:
    async def test_explicit_token_without_project_is_returned(self):
        get_project = AsyncMock()
        with patch.object(scan_operations.Project, "get", new=get_project):
            token = await scan_operations._resolve_scan_credential(
                _scan_request(project_id=None, access_token=synthetic('  typ', 'ed-to', 'ken  '))
            )
        assert token == synthetic('typed', '-toke', 'n')
        get_project.assert_not_awaited()

    async def test_no_project_and_no_token_returns_none(self):
        with patch.object(
            scan_operations.Project, "get", new=AsyncMock()
        ) as get_project:
            token = await scan_operations._resolve_scan_credential(
                _scan_request(project_id=None, access_token=None)
            )
        assert token is None
        get_project.assert_not_awaited()

    async def test_project_saved_token_is_resolved(self):
        project = _project()
        resolver = AsyncMock(
            return_value=ResolvedCredential(
                token=synthetic('saved', '-toke', 'n'), source="saved_token"
            )
        )
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ) as get_project,
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            token = await scan_operations._resolve_scan_credential(_scan_request())

        assert token == synthetic('saved', '-toke', 'n')
        get_project.assert_awaited_once_with("project-1")
        resolver.assert_awaited_once_with(project, explicit_token=None)

    async def test_explicit_token_is_forwarded_for_project(self):
        project = _project()
        resolver = AsyncMock(
            return_value=ResolvedCredential(
                token=synthetic('typed', '-toke', 'n'), source="explicit_token"
            )
        )
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ),
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            token = await scan_operations._resolve_scan_credential(
                _scan_request(access_token=synthetic('  typ', 'ed-to', 'ken  '))
            )

        assert token == synthetic('typed', '-toke', 'n')
        resolver.assert_awaited_once_with(project, explicit_token=synthetic('typed', '-toke', 'n'))

    async def test_connection_backed_project_resolves_read_token(self):
        project = _project()
        resolver = AsyncMock(
            return_value=ResolvedCredential(
                token=synthetic('conne', 'ction', '-toke', 'n'), source="github_connection"
            )
        )
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ),
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            token = await scan_operations._resolve_scan_credential(_scan_request())

        assert token == synthetic('conne', 'ction', '-toke', 'n')

    async def test_mismatched_repository_url_skips_project_credential(self):
        project = _project()
        resolver = AsyncMock()
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ),
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            token = await scan_operations._resolve_scan_credential(
                _scan_request(repository_url="https://attacker.example/app.git")
            )

        assert token is None
        resolver.assert_not_awaited()

    async def test_mismatched_repository_url_keeps_explicit_token(self):
        project = _project()
        resolver = AsyncMock()
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ),
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            token = await scan_operations._resolve_scan_credential(
                _scan_request(
                    repository_url="https://attacker.example/app.git",
                    access_token=synthetic('typed', '-toke', 'n'),
                )
            )

        assert token == synthetic('typed', '-toke', 'n')
        resolver.assert_not_awaited()

    async def test_equivalent_repository_url_uses_project_credential(self):
        project = _project()
        project.repository.url = "https://github.com/acme/app/"
        resolver = AsyncMock(
            return_value=ResolvedCredential(
                token=synthetic('saved', '-toke', 'n'), source="saved_token"
            )
        )
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ),
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            token = await scan_operations._resolve_scan_credential(_scan_request())

        assert token == synthetic('saved', '-toke', 'n')
        resolver.assert_awaited_once_with(project, explicit_token=None)

    async def test_connection_issue_raises_safe_scan_credential_error(self):
        project = _project()
        resolver = AsyncMock(
            return_value=ResolvedCredential(
                token=None,
                source="github_connection",
                issue="github_reconnect_required",
            )
        )
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ),
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            with pytest.raises(RepositoryCredentialError) as excinfo:
                await scan_operations._resolve_scan_credential(_scan_request())

        assert str(excinfo.value) == SCAN_CREDENTIAL_ERROR

    async def test_resolver_error_maps_to_safe_scan_credential_error(self):
        project = _project()
        resolver = AsyncMock(
            side_effect=RepositoryCredentialError(INVALID_STORED_TOKEN_MESSAGE)
        )
        with (
            patch.object(
                scan_operations.Project,
                "get",
                new=AsyncMock(return_value=project),
            ),
            patch.object(
                scan_operations,
                "resolve_project_read_credential",
                new=resolver,
            ),
        ):
            with pytest.raises(RepositoryCredentialError) as excinfo:
                await scan_operations._resolve_scan_credential(_scan_request())

        assert str(excinfo.value) == SCAN_CREDENTIAL_ERROR
        assert "decrypted" not in str(excinfo.value)

    async def test_missing_project_falls_back_to_explicit_token(self):
        with patch.object(
            scan_operations.Project, "get", new=AsyncMock(return_value=None)
        ):
            token = await scan_operations._resolve_scan_credential(
                _scan_request(access_token=synthetic('typed', '-toke', 'n'))
            )

        assert token == synthetic('typed', '-toke', 'n')

    async def test_project_lookup_error_falls_back_to_anonymous(self, caplog):
        with patch.object(
            scan_operations.Project,
            "get",
            new=AsyncMock(side_effect=RuntimeError("db ghp_secret")),
        ):
            with caplog.at_level("WARNING"):
                token = await scan_operations._resolve_scan_credential(
                    _scan_request()
                )

        assert token is None
        assert "ghp_secret" not in caplog.text


class TestScanProjectPermission:
    async def test_allows_user_with_scan_permission(self):
        project = _project()
        get_project = AsyncMock(return_value=project)
        check = AsyncMock(return_value=True)
        with (
            patch.object(
                scan_operations.project_service,
                "get_project_by_id",
                new=get_project,
            ),
            patch.object(
                scan_operations.project_service,
                "user_has_permission",
                new=check,
            ),
        ):
            await scan_operations._verify_scan_project_access(
                "project-1", "user-1"
            )

        get_project.assert_awaited_once_with("project-1", "user-1")
        check.assert_awaited_once_with(project, "user-1", "scan")

    async def test_missing_project_returns_404(self):
        with patch.object(
            scan_operations.project_service,
            "get_project_by_id",
            new=AsyncMock(return_value=None),
        ):
            with pytest.raises(HTTPException) as excinfo:
                await scan_operations._verify_scan_project_access(
                    "project-1", "user-1"
                )

        assert excinfo.value.status_code == 404
        assert excinfo.value.detail == "Project not found"

    async def test_scan_permission_denied_returns_403(self):
        with (
            patch.object(
                scan_operations.project_service,
                "get_project_by_id",
                new=AsyncMock(return_value=_project()),
            ),
            patch.object(
                scan_operations.project_service,
                "user_has_permission",
                new=AsyncMock(return_value=False),
            ),
        ):
            with pytest.raises(HTTPException) as excinfo:
                await scan_operations._verify_scan_project_access(
                    "project-1", "user-1"
                )

        assert excinfo.value.status_code == 403
        assert excinfo.value.detail == (
            "You don't have permission to scan this project"
        )

    async def test_project_load_http_exception_passes_through(self):
        check = AsyncMock()
        with (
            patch.object(
                scan_operations.project_service,
                "get_project_by_id",
                new=AsyncMock(
                    side_effect=HTTPException(
                        status_code=403,
                        detail="You don't have access to this project",
                    )
                ),
            ),
            patch.object(
                scan_operations.project_service,
                "user_has_permission",
                new=check,
            ),
        ):
            with pytest.raises(HTTPException) as excinfo:
                await scan_operations._verify_scan_project_access(
                    "project-1", "user-1"
                )

        assert excinfo.value.status_code == 403
        assert excinfo.value.detail == "You don't have access to this project"
        check.assert_not_awaited()

    async def test_no_project_id_skips_checks(self):
        get_project = AsyncMock()
        check = AsyncMock()
        with (
            patch.object(
                scan_operations.project_service,
                "get_project_by_id",
                new=get_project,
            ),
            patch.object(
                scan_operations.project_service,
                "user_has_permission",
                new=check,
            ),
        ):
            await scan_operations._verify_scan_project_access(None, "user-1")

        get_project.assert_not_awaited()
        check.assert_not_awaited()

    def test_submit_scan_preserves_http_exception(self):
        app.dependency_overrides.clear()
        user = MagicMock(spec=User)
        user.id = "user-1"
        user.username = "tester"

        async def _override():
            return user

        app.dependency_overrides[get_current_user] = _override
        denied = AsyncMock(
            side_effect=HTTPException(status_code=403, detail="No scan access")
        )
        with patch.object(
            scan_operations, "_verify_scan_project_access", new=denied
        ):
            response = TestClient(app).post(
                "/api/webhook/scan",
                json={
                    "repository_url": "https://github.com/acme/app.git",
                    "branch": "main",
                    "scan_types": ["sast"],
                    "project_id": "project-1",
                },
            )

        assert response.status_code == 403
        assert response.json()["detail"] == "No scan access"


class _ReportQuery:
    def __init__(self, report, updates):
        self.report = report
        self.updates = updates

    def __await__(self):
        async def _resolve():
            return self.report

        return _resolve().__await__()

    async def update(self, payload, *_args, **_kwargs):
        self.updates.append(payload)
        return None


def _minimal_scan_result():
    return {
        "total_findings": 0,
        "findings_by_severity": {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
        },
        "detailed_findings": [],
        "repository_metadata": {},
        "scan_metadata": {
            "scan_types": ["sast"],
            "requested_scan_types": ["sast"],
            "unsupported_scan_types": [],
            "failed_stages": [],
            "tools_used": ["bandit"],
            "scanned_files": {},
        },
    }


async def _run_process_scan(scanner, credential):
    report = MagicMock()
    report.user_id = "user-1"
    updates = []
    scan_report_cls = MagicMock()
    scan_report_cls.find_one = MagicMock(
        side_effect=lambda *_args: _ReportQuery(report, updates)
    )
    ws = MagicMock()
    ws.notify_scan_started = AsyncMock()
    ws.notify_scan_progress = AsyncMock()
    ws.notify_scan_completed = AsyncMock()
    ws.notify_scan_failed = AsyncMock()
    ws.notify_critical_vulnerability = AsyncMock()
    project_service = MagicMock()
    project_service.update_project_from_scan = AsyncMock(return_value=None)
    notification_service = MagicMock()
    notification_service.send_scan_completed = AsyncMock()
    if isinstance(credential, BaseException):
        credential_mock = AsyncMock(side_effect=credential)
    else:
        credential_mock = AsyncMock(return_value=credential)

    with (
        patch.object(
            scan_operations, "get_security_scanner", return_value=scanner
        ),
        patch.object(scan_operations, "ScanReport", scan_report_cls),
        patch.object(scan_operations, "ws_manager", ws),
        patch.object(scan_operations, "project_service", project_service),
        patch.object(
            scan_operations,
            "_resolve_scan_credential",
            new=credential_mock,
        ),
        patch.object(scan_operations, "enrich_detailed_findings", AsyncMock()),
        patch.object(scan_operations, "schedule_post_scan_ai"),
        patch.object(scan_operations, "SecretHistoryService"),
        patch.object(
            scan_operations.ServiceRegistry,
            "get_threat_intelligence",
            return_value=None,
        ),
        patch(
            "services.compliance.compliance_analyzer.ComplianceAnalysisService"
        ) as compliance_cls,
        patch(
            "services.notifications.notification_service.NotificationService",
            return_value=notification_service,
        ),
        patch.object(settings, "use_mock_scanners", True),
    ):
        compliance_cls.return_value.analyze_scan_for_compliance = AsyncMock(
            return_value=None
        )
        result = await scan_operations.process_real_scan(
            "scan-credential-test", _scan_request(), _git_metadata()
        )
    return result, updates, ws


class TestProcessRealScanCredentials:
    async def test_forwards_resolved_token_and_never_persists_it(self):
        scanner = MagicMock()
        scanner.scan_repository = AsyncMock(
            return_value=_minimal_scan_result()
        )
        token = synthetic('ghp_s', 'can_s', 'ecret')

        result, updates, ws = await _run_process_scan(scanner, token)

        assert result == "completed"
        kwargs = scanner.scan_repository.await_args.kwargs
        assert kwargs["access_token"] == token
        assert kwargs["scan_types"] == ["sast"]
        assert token not in repr(updates)
        assert any(
            isinstance(update, dict)
            and update.get("$set", {}).get("status") == ScanStatus.COMPLETED
            for update in updates
        )
        ws.notify_scan_completed.assert_awaited_once()

    async def test_omits_token_kwarg_for_anonymous_scan(self):
        scanner = MagicMock()
        scanner.scan_repository = AsyncMock(
            return_value=_minimal_scan_result()
        )

        result, _updates, _ws = await _run_process_scan(scanner, None)

        assert result == "completed"
        kwargs = scanner.scan_repository.await_args.kwargs
        assert "access_token" not in kwargs

    async def test_maps_credential_error_to_clear_safe_failure(self):
        scanner = MagicMock()
        scanner.scan_repository = AsyncMock()

        result, updates, ws = await _run_process_scan(
            scanner, RepositoryCredentialError(SCAN_CREDENTIAL_ERROR)
        )

        assert result == "failed"
        scanner.scan_repository.assert_not_awaited()
        assert updates[-1]["$set"]["status"] == ScanStatus.FAILED
        assert updates[-1]["$set"]["error_message"] == SCAN_CREDENTIAL_ERROR
        assert SCAN_CREDENTIAL_ERROR not in repr(updates[:-1])
        failed = ws.notify_scan_failed.await_args
        assert failed.args[2] == SCAN_CREDENTIAL_ERROR
