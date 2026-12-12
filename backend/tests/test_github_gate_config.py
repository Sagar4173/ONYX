"""Tests for the GitHub gate configuration and installation routes."""
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from pymongo.errors import DuplicateKeyError

from database import require_beanie
from models.gate import GatePolicy
from models.github_app import GitHubGateConfig
from routes import github_app as github_routes
from routes.dependencies import get_current_user, require_admin
from utils.datetime_utils import utc_now

SHA_A = "a" * 40


@pytest.fixture
def configured(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "github_app_enabled", True)
    monkeypatch.setattr(settings, "github_host", "github.com")
    return settings


@pytest.fixture
def client(test_app):
    user = MagicMock()
    user.id = "user-1"

    async def _override():
        return user

    test_app.app.dependency_overrides[get_current_user] = _override
    test_app.app.dependency_overrides[require_admin] = _override
    test_app.app.dependency_overrides[require_beanie] = lambda: None
    yield test_app
    test_app.app.dependency_overrides.clear()


def _project(url="https://github.com/acme/app.git"):
    project = MagicMock()
    project.id = "project-1"
    project.repository.url = url
    return project


def _config(**overrides):
    values = {
        "project_id": "project-1",
        "installation_id": 7,
        "repository_full_name": "acme/app",
        "enabled": True,
        "check_name": "ONYX Security Gate",
        "updated_at": utc_now(),
    }
    values.update(overrides)
    return GitHubGateConfig.model_construct(**values)


def _patch_permission(monkeypatch, allowed=True):
    monkeypatch.setattr(
        github_routes.project_service,
        "user_has_permission",
        AsyncMock(return_value=allowed),
    )


_MISSING = object()


def _patch_project(monkeypatch, project=_MISSING):
    monkeypatch.setattr(
        github_routes.Project,
        "get",
        AsyncMock(
            return_value=_project() if project is _MISSING else project
        ),
    )


def _patch_config_lookup(monkeypatch, config):
    # Beanie 1.30 resolves a collection during normal document construction;
    # these tests do not touch MongoDB.
    monkeypatch.setattr(
        github_routes.GitHubGateConfig,
        "get_motor_collection",
        classmethod(lambda cls: None),
    )
    monkeypatch.setattr(
        github_routes.GitHubGateConfig,
        "find_one",
        AsyncMock(return_value=config),
    )


class TestGetConfig:
    def test_returns_the_config(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, _config())

        response = client.get("/api/github/gate-config/project-1")

        assert response.status_code == 200
        body = response.json()
        assert body["repository_full_name"] == "acme/app"
        assert body["check_name"] == "ONYX Security Gate"
        assert "policy" in body

    def test_missing_project_returns_404(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch, project=None)

        response = client.get("/api/github/gate-config/project-1")

        assert response.status_code == 404

    def test_missing_permission_returns_403(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch, allowed=False)
        _patch_project(monkeypatch)

        response = client.get("/api/github/gate-config/project-1")

        assert response.status_code == 403

    def test_missing_config_returns_404(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)

        response = client.get("/api/github/gate-config/project-1")

        assert response.status_code == 404

    def test_disabled_app_returns_503(
        self, client, configured, monkeypatch
    ):
        monkeypatch.setattr(configured, "github_app_enabled", False)
        response = client.get("/api/github/gate-config/project-1")
        assert response.status_code == 503


class TestPutConfig:
    def _install(self, monkeypatch, suspended=None):
        installation = MagicMock()
        installation.suspended_at = suspended
        monkeypatch.setattr(
            github_routes.GitHubInstallation,
            "find_one",
            AsyncMock(return_value=installation),
        )

    def _body(self, **overrides):
        values = {
            "installation_id": 7,
            "check_name": "ONYX Security Gate",
            "enabled": True,
        }
        values.update(overrides)
        return values

    def test_creates_a_config_after_verifying_repository_access(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch)
        get_repository = AsyncMock(return_value={"full_name": "acme/app"})
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            get_repository,
        )
        inserted = []

        async def _insert(document):
            inserted.append(document)

        monkeypatch.setattr(
            github_routes.GitHubGateConfig, "insert", _insert
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 200
        assert response.json()["repository_full_name"] == "acme/app"
        get_repository.assert_awaited_once_with("acme/app", 7)
        assert len(inserted) == 1
        assert inserted[0].project_id == "project-1"

    def test_stores_the_derived_name_when_none_is_supplied(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch)
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            AsyncMock(return_value={}),
        )
        inserted = []

        async def _insert(document):
            inserted.append(document)

        monkeypatch.setattr(
            github_routes.GitHubGateConfig, "insert", _insert
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 200
        assert response.json()["repository_full_name"] == "acme/app"
        assert inserted[0].repository_full_name == "acme/app"

    def test_name_mismatch_returns_400(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)

        response = client.put(
            "/api/github/gate-config/project-1",
            json=self._body(repository_full_name="other/app"),
        )

        assert response.status_code == 400

    def test_non_https_project_url_returns_400(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch, _project("http://github.com/acme/app"))

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 400

    def test_missing_installation_returns_400(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        monkeypatch.setattr(
            github_routes.GitHubInstallation,
            "find_one",
            AsyncMock(return_value=None),
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 400

    def test_suspended_installation_returns_400(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch, suspended=utc_now())

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 400

    def test_unreadable_repository_returns_400(
        self, client, configured, monkeypatch
    ):
        from services.github_app.client import GitHubAppError

        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch)
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            AsyncMock(side_effect=GitHubAppError(404, "Not Found")),
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 400

    def test_github_failure_returns_502(
        self, client, configured, monkeypatch
    ):
        from services.github_app.client import GitHubAppError

        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch)
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            AsyncMock(side_effect=GitHubAppError(500, "down")),
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 502

    def test_disabled_config_skips_installation_checks(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        find_installation = AsyncMock()
        monkeypatch.setattr(
            github_routes.GitHubInstallation,
            "find_one",
            find_installation,
        )
        inserted = []

        async def _insert(document):
            inserted.append(document)

        monkeypatch.setattr(
            github_routes.GitHubGateConfig, "insert", _insert
        )

        response = client.put(
            "/api/github/gate-config/project-1",
            json=self._body(enabled=False),
        )

        assert response.status_code == 200
        find_installation.assert_not_awaited()
        assert inserted[0].enabled is False

    def test_duplicate_repository_is_409(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)
        self._install(monkeypatch)
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            AsyncMock(return_value={}),
        )
        monkeypatch.setattr(
            github_routes.GitHubGateConfig,
            "insert",
            AsyncMock(side_effect=DuplicateKeyError("duplicate")),
        )
        monkeypatch.setattr(
            github_routes.GitHubGateConfig,
            "get_motor_collection",
            classmethod(lambda cls: None),
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 409

    def test_existing_config_is_updated(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        existing = MagicMock()
        existing.project_id = "project-1"
        existing.installation_id = 7
        existing.repository_full_name = "acme/app"
        existing.enabled = True
        existing.check_name = "Old Name"
        existing.policy = GatePolicy()
        existing.updated_at = utc_now()
        existing.save = AsyncMock()
        _patch_config_lookup(monkeypatch, existing)
        self._install(monkeypatch)
        monkeypatch.setattr(
            "routes.github_app.github_app_client.get_repository",
            AsyncMock(return_value={}),
        )

        response = client.put(
            "/api/github/gate-config/project-1", json=self._body()
        )

        assert response.status_code == 200
        assert existing.check_name == "ONYX Security Gate"
        existing.save.assert_awaited_once()


class TestDeleteConfig:
    def test_deletes_the_config(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        config = MagicMock()
        config.delete = AsyncMock()
        _patch_config_lookup(monkeypatch, config)

        response = client.delete("/api/github/gate-config/project-1")

        assert response.status_code == 204
        config.delete.assert_awaited_once()

    def test_missing_config_returns_404(
        self, client, configured, monkeypatch
    ):
        _patch_permission(monkeypatch)
        _patch_project(monkeypatch)
        _patch_config_lookup(monkeypatch, None)

        response = client.delete("/api/github/gate-config/project-1")

        assert response.status_code == 404


class TestInstallations:
    def test_lists_installations(self, client, configured, monkeypatch):
        installation = MagicMock()
        installation.installation_id = 7
        installation.account_login = "acme"
        installation.account_type = "Organization"
        installation.repository_selection = "all"
        installation.suspended_at = None
        installation.updated_at = utc_now()
        monkeypatch.setattr(
            github_routes.GitHubInstallation,
            "find_all",
            MagicMock(
                return_value=MagicMock(
                    to_list=AsyncMock(return_value=[installation])
                )
            ),
        )

        response = client.get("/api/github/installations")

        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["installation_id"] == 7
        assert body[0]["account_login"] == "acme"
        assert body[0]["account_type"] == "Organization"
        assert body[0]["repository_selection"] == "all"
        assert body[0]["suspended"] is False
        assert datetime.fromisoformat(
            body[0]["updated_at"].replace("Z", "+00:00")
        ) == installation.updated_at

    def test_sync_returns_the_count(
        self, client, configured, monkeypatch
    ):
        monkeypatch.setattr(
            "routes.github_app.github_service.sync_installations",
            AsyncMock(return_value=3),
        )

        response = client.post("/api/github/installations/sync")

        assert response.status_code == 200
        assert response.json() == {"synced": 3}

    def test_sync_failure_returns_502(
        self, client, configured, monkeypatch
    ):
        from services.github_app.client import GitHubAppError

        monkeypatch.setattr(
            "routes.github_app.github_service.sync_installations",
            AsyncMock(side_effect=GitHubAppError(None, "failed")),
        )

        response = client.post("/api/github/installations/sync")

        assert response.status_code == 502
