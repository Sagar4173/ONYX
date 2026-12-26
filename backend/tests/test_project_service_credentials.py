from tests.secret_fixtures import synthetic
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from bson import ObjectId
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import app
from models.base import ProjectCategory
from models.project import (
    CredentialSource,
    Project,
    ProjectCreateRequest,
    ProjectUpdateRequest,
    RepositoryConfig,
    ScanConfiguration,
)
from models.user import User
from routes.dependencies import get_current_user
from routes.projects import crud
from services.infrastructure.encryption_service import EncryptionService
from services.infrastructure.project_service import ProjectService
from utils import secret_storage
from utils.secret_storage import decrypt_secret, encrypt_secret, is_encrypted_secret


@pytest.fixture(autouse=True)
def _isolated_encryption(monkeypatch):
    service = EncryptionService(key="unit-test-secret-key-for-storage")
    monkeypatch.setattr(secret_storage, "encryption_service", service)


@pytest.fixture(autouse=True)
def _oauth_unconfigured(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "github_oauth_client_id", "")
    monkeypatch.setattr(settings, "github_oauth_client_secret", "")
    monkeypatch.setattr(settings, "github_oauth_redirect_uri", "")


@pytest.fixture(autouse=True)
def _saved(monkeypatch):
    save = AsyncMock()
    monkeypatch.setattr(Project, "save", save)
    return save


@pytest.fixture(autouse=True)
def _project_query_fields(monkeypatch):
    # Beanie installs Document query-field expressions during init_beanie.
    # These unit tests patch find_one without initializing a database.
    monkeypatch.setattr(Project, "name", MagicMock(), raising=False)
    monkeypatch.setattr(Project, "owner_id", MagicMock(), raising=False)
    monkeypatch.setattr(
        Project, "get_motor_collection", MagicMock(return_value=MagicMock())
    )


def _configure_oauth(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "github_oauth_client_id", "cid")
    monkeypatch.setattr(settings, "github_oauth_client_secret", "csecret")
    monkeypatch.setattr(
        settings,
        "github_oauth_redirect_uri",
        "https://onyx.example.com/api/integrations/github/callback",
    )


def _create_request(**overrides):
    payload = {"name": "Demo", "repository": {"url": "https://github.com/acme/app"}}
    payload.update(overrides)
    return ProjectCreateRequest(**payload)


def _project(
    *,
    owner_id="owner-1",
    url="https://github.com/acme/app",
    access_token=None,
    source=CredentialSource.NONE,
    category=ProjectCategory.OTHER,
    custom_category=None,
    scan_paths=None,
    exclude_paths=None,
    scan_schedule=None,
):
    return Project.model_construct(
        name="Demo",
        category=category,
        custom_category=custom_category,
        repository=RepositoryConfig(
            url=url,
            branch="main",
            access_token=access_token,
            credential_source=source,
            scan_paths=scan_paths or ["/"],
            exclude_paths=exclude_paths or [],
        ),
        scan_config=ScanConfiguration(scan_schedule=scan_schedule),
        owner_id=owner_id,
        created_by=owner_id,
    )


def _patch_lookup(service, project, monkeypatch, allowed=True):
    monkeypatch.setattr(service, "get_project_by_id", AsyncMock(return_value=project))
    monkeypatch.setattr(service, "user_has_permission", AsyncMock(return_value=allowed))


@pytest.mark.asyncio
async def test_create_encrypts_top_level_token():
    service = ProjectService()
    with patch(
        "services.infrastructure.project_service.Project.find_one",
        new=AsyncMock(return_value=None),
    ):
        project = await service.create_project(
            _create_request(access_token=synthetic('ghp_n', 'ew_se', 'cret')), "owner-1"
        )

    assert project.repository.credential_source == CredentialSource.TOKEN
    assert is_encrypted_secret(project.repository.access_token)
    assert decrypt_secret(project.repository.access_token) == "ghp_new_secret"
    assert "ghp_new_secret" not in repr(project)


@pytest.mark.asyncio
async def test_create_encrypts_legacy_repository_body_token():
    service = ProjectService()
    request = _create_request(
        repository={"url": "https://github.com/acme/app", "access_token": synthetic('ghp_b', 'ody_s', 'ecret')}
    )
    with patch(
        "services.infrastructure.project_service.Project.find_one",
        new=AsyncMock(return_value=None),
    ):
        project = await service.create_project(request, "owner-1")

    assert project.repository.credential_source == CredentialSource.TOKEN
    assert decrypt_secret(project.repository.access_token) == "ghp_body_secret"
    assert "ghp_body_secret" not in repr(project)


@pytest.mark.asyncio
async def test_create_category_rules_clean_or_clear_custom_category():
    service = ProjectService()
    with patch(
        "services.infrastructure.project_service.Project.find_one",
        new=AsyncMock(return_value=None),
    ):
        custom = await service.create_project(
            _create_request(category="other", custom_category="  Internal   Tools "),
            "owner-1",
        )
        builtin = await service.create_project(
            _create_request(category="web_application", custom_category="Should Clear"),
            "owner-1",
        )

    assert custom.category == ProjectCategory.OTHER
    assert custom.custom_category == "Internal Tools"
    assert builtin.custom_category is None


@pytest.mark.asyncio
async def test_create_binds_owner_connection_when_configured_and_active(monkeypatch):
    _configure_oauth(monkeypatch)
    oauth = MagicMock()
    oauth.has_active_connection = AsyncMock(return_value=True)
    service = ProjectService()
    with (
        patch(
            "services.infrastructure.project_service.Project.find_one",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "services.infrastructure.project_service.get_github_oauth_service",
            return_value=oauth,
        ),
    ):
        project = await service.create_project(
            _create_request(use_github_connection=True), "owner-1"
        )

    assert project.repository.credential_source == CredentialSource.GITHUB_CONNECTION
    assert project.repository.access_token is None
    oauth.has_active_connection.assert_awaited_once_with("owner-1")


@pytest.mark.asyncio
async def test_create_rejects_inactive_connection_binding(monkeypatch):
    _configure_oauth(monkeypatch)
    oauth = MagicMock()
    oauth.has_active_connection = AsyncMock(return_value=False)
    service = ProjectService()
    with (
        patch(
            "services.infrastructure.project_service.Project.find_one",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "services.infrastructure.project_service.get_github_oauth_service",
            return_value=oauth,
        ),
    ):
        with pytest.raises(HTTPException) as excinfo:
            await service.create_project(_create_request(use_github_connection=True), "owner-1")

    assert excinfo.value.status_code == 400
    assert "active GitHub connection" in excinfo.value.detail


@pytest.mark.asyncio
async def test_create_rejects_non_canonical_connection_url_before_oauth(monkeypatch):
    _configure_oauth(monkeypatch)
    oauth = MagicMock()
    service = ProjectService()
    with (
        patch(
            "services.infrastructure.project_service.Project.find_one",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "services.infrastructure.project_service.get_github_oauth_service",
            return_value=oauth,
        ),
    ):
        with pytest.raises(HTTPException) as excinfo:
            await service.create_project(
                _create_request(
                    repository={"url": "https://gitlab.com/acme/app"},
                    use_github_connection=True,
                ),
                "owner-1",
            )

    assert excinfo.value.status_code == 400
    assert excinfo.value.detail == (
        "GitHub connection can only be used with "
        "https://github.com/owner/repo repositories."
    )
    oauth.has_active_connection.assert_not_called()


@pytest.mark.asyncio
async def test_update_url_change_clears_saved_token(monkeypatch):
    service = ProjectService()
    project = _project(
        access_token=encrypt_secret("old-token"), source=CredentialSource.TOKEN
    )
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(repository={"url": "https://github.com/acme/other"}),
        "owner-1",
    )

    assert project.repository.url == "https://github.com/acme/other"
    assert project.repository.access_token is None
    assert project.repository.credential_source == CredentialSource.NONE


@pytest.mark.asyncio
async def test_update_url_change_accepts_replacement_token_same_save(monkeypatch):
    service = ProjectService()
    project = _project(
        access_token=encrypt_secret("old-token"), source=CredentialSource.TOKEN
    )
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(
            repository={"url": "https://github.com/acme/other"},
            access_token=synthetic('ghp_r', 'eplac', 'ement'),
        ),
        "owner-1",
    )

    assert project.repository.credential_source == CredentialSource.TOKEN
    assert is_encrypted_secret(project.repository.access_token)
    assert decrypt_secret(project.repository.access_token) == "ghp_replacement"


@pytest.mark.asyncio
async def test_update_clear_credential_removes_binding(monkeypatch):
    service = ProjectService()
    project = _project(source=CredentialSource.GITHUB_CONNECTION)
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(clear_credential=True),
        "owner-1",
    )

    assert project.repository.credential_source == CredentialSource.NONE
    assert project.repository.access_token is None


@pytest.mark.asyncio
async def test_update_non_owner_cannot_bind_connection(monkeypatch):
    _configure_oauth(monkeypatch)
    service = ProjectService()
    project = _project(owner_id="owner-1")
    _patch_lookup(service, project, monkeypatch)
    oauth = MagicMock()
    with patch(
        "services.infrastructure.project_service.get_github_oauth_service",
        return_value=oauth,
    ):
        with pytest.raises(HTTPException) as excinfo:
            await service.update_project(
                "project-1",
                ProjectUpdateRequest(use_github_connection=True),
                "editor-2",
            )

    assert excinfo.value.status_code == 403
    assert "Only the project owner" in excinfo.value.detail
    oauth.has_active_connection.assert_not_called()


@pytest.mark.asyncio
async def test_update_owner_binds_active_connection(monkeypatch):
    _configure_oauth(monkeypatch)
    service = ProjectService()
    project = _project(
        owner_id="owner-1",
        access_token=encrypt_secret("old-token"),
        source=CredentialSource.TOKEN,
    )
    _patch_lookup(service, project, monkeypatch)
    oauth = MagicMock()
    oauth.has_active_connection = AsyncMock(return_value=True)
    with patch(
        "services.infrastructure.project_service.get_github_oauth_service",
        return_value=oauth,
    ):
        await service.update_project(
            "project-1",
            ProjectUpdateRequest(use_github_connection=True),
            "owner-1",
        )

    assert project.repository.credential_source == CredentialSource.GITHUB_CONNECTION
    assert project.repository.access_token is None
    oauth.has_active_connection.assert_awaited_once_with("owner-1")


@pytest.mark.asyncio
async def test_update_non_owner_cannot_remove_connection_binding(monkeypatch):
    service = ProjectService()
    project = _project(owner_id="owner-1", source=CredentialSource.GITHUB_CONNECTION)
    _patch_lookup(service, project, monkeypatch)
    with pytest.raises(HTTPException) as excinfo:
        await service.update_project(
            "project-1",
            ProjectUpdateRequest(clear_credential=True),
            "editor-2",
        )

    assert excinfo.value.status_code == 403
    assert "Only the project owner can remove" in excinfo.value.detail


@pytest.mark.asyncio
async def test_update_rejects_connection_binding_when_oauth_unconfigured(monkeypatch):
    service = ProjectService()
    project = _project(owner_id="owner-1")
    _patch_lookup(service, project, monkeypatch)
    with pytest.raises(HTTPException) as excinfo:
        await service.update_project(
            "project-1",
            ProjectUpdateRequest(use_github_connection=True),
            "owner-1",
        )

    assert excinfo.value.status_code == 400
    assert "not configured" in excinfo.value.detail


@pytest.mark.asyncio
async def test_update_preserves_hidden_repository_and_scan_fields(monkeypatch):
    service = ProjectService()
    project = _project(
        scan_paths=["/src"],
        exclude_paths=["/tests"],
        scan_schedule="0 2 * * *",
    )
    project.scan_config.enabled_scanners = ["sast"]
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(
            repository={"url": "https://github.com/acme/app", "branch": "release"},
            scan_config={
                "enabled_scanners": ["sast"],
                "auto_scan_on_push": True,
                "scan_timeout_minutes": 30,
            },
        ),
        "owner-1",
    )

    assert project.repository.branch == "release"
    assert project.repository.scan_paths == ["/src"]
    assert project.repository.exclude_paths == ["/tests"]
    assert project.scan_config.scan_schedule == "0 2 * * *"
    assert project.scan_config.enabled_scanners == ["sast"]
    assert project.scan_config.auto_scan_on_push is True
    assert project.scan_config.scan_timeout_minutes == 30


@pytest.mark.asyncio
async def test_update_partial_scan_config_preserves_dast_and_lynis_settings(
    monkeypatch,
):
    from config import settings

    monkeypatch.setattr(settings, "dast_target_allowlist", "")
    service = ProjectService()
    project = _project()
    from utils.scan_selection import ScanMode

    project.scan_config = ScanConfiguration(
        scan_mode=ScanMode.FULL_ASSESSMENT,
        enabled_scanners=["nuclei", "lynis"],
        dast_target_url="https://staging.example.com/app",
        dast_authorized=True,
        host_audit_enabled=True,
        scan_timeout_minutes=60,
    )
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(scan_config={"scan_timeout_minutes": 45}),
        "owner-1",
    )

    assert project.scan_config.scan_timeout_minutes == 45
    assert project.scan_config.enabled_scanners == ["nuclei", "lynis"]
    assert project.scan_config.dast_target_url == "https://staging.example.com/app"
    assert project.scan_config.host_audit_enabled is True
    assert project.scan_config.dast_authorized is True

    from fastapi import HTTPException

    with pytest.raises(HTTPException, match="host audit"):
        await service.update_project(
            "project-1",
            ProjectUpdateRequest(scan_config={"host_audit_enabled": False}),
            "owner-1",
        )
    assert project.scan_config.host_audit_enabled is True


@pytest.mark.asyncio
async def test_update_custom_category_rules(monkeypatch):
    service = ProjectService()
    project = _project(category=ProjectCategory.OTHER, custom_category="Old Tools")
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(category=ProjectCategory.WEB_APPLICATION),
        "owner-1",
    )
    assert project.custom_category is None

    await service.update_project(
        "project-1",
        ProjectUpdateRequest(category=ProjectCategory.OTHER, custom_category="  New   Tools "),
        "owner-1",
    )
    assert project.category == ProjectCategory.OTHER
    assert project.custom_category == "New Tools"


@pytest.mark.asyncio
async def test_update_reencrypts_legacy_plaintext_token_on_save(monkeypatch):
    service = ProjectService()
    project = _project(access_token=synthetic('legac', 'y-pla', 'intex', 't'))
    _patch_lookup(service, project, monkeypatch)
    await service.update_project(
        "project-1",
        ProjectUpdateRequest(name="Renamed"),
        "owner-1",
    )

    assert project.name == "Renamed"
    assert project.repository.credential_source == CredentialSource.TOKEN
    assert is_encrypted_secret(project.repository.access_token)
    assert decrypt_secret(project.repository.access_token) == "legacy-plaintext"


def test_crud_routes_return_redacted_repository_credentials():
    project = Project.model_construct(
        id=ObjectId(),
        name="Demo",
        category=ProjectCategory.OTHER,
        custom_category="Internal Tools",
        repository=RepositoryConfig(
            url="https://github.com/acme/app",
            access_token=synthetic('plain', 'text-', 'secre', 't'),
            credential_source=CredentialSource.TOKEN,
        ),
        owner_id="user-1",
        created_by="user-1",
    )
    user = MagicMock(spec=User)
    user.id = "user-1"
    user.username = "tester"

    async def override():
        return user

    app.dependency_overrides[get_current_user] = override
    try:
        with (
            patch.object(crud.project_service, "create_project", new=AsyncMock(return_value=project)),
            patch.object(crud.project_service, "get_project_by_id", new=AsyncMock(return_value=project)),
            patch.object(crud.project_service, "update_project", new=AsyncMock(return_value=project)),
        ):
            client = TestClient(app)
            created = client.post(
                "/api/projects/",
                json={"name": "Demo", "repository": {"url": "https://github.com/acme/app"}},
            )
            fetched = client.get(f"/api/projects/{project.id}")
            updated = client.put(f"/api/projects/{project.id}", json={"name": "Demo"})
    finally:
        app.dependency_overrides.clear()

    assert created.status_code == 201
    assert fetched.status_code == 200
    assert updated.status_code == 200
    for response in (created, fetched, updated):
        body = response.json()
        assert body["custom_category"] == "Internal Tools"
        assert body["repository"]["credential_source"] == "token"
        assert body["repository"]["has_saved_token"] is True
        assert "access_token" not in body["repository"]
        assert "plaintext-secret" not in response.text
