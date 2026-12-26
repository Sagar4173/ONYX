"""Tests for repository, live, and full-assessment scan modes."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from models.project import (
    Project,
    ProjectCreateRequest,
    ProjectUpdateRequest,
    RepositoryConfig,
    ScanConfiguration,
)
from routes.webhook.schemas import ScanRequest
from services.infrastructure.project_service import ProjectService
from utils.scan_selection import ScanMode


@pytest.fixture(autouse=True)
def _saved(monkeypatch):
    save = AsyncMock()
    monkeypatch.setattr(Project, "save", save)
    monkeypatch.setattr(Project, "name", MagicMock(), raising=False)
    monkeypatch.setattr(Project, "owner_id", MagicMock(), raising=False)
    monkeypatch.setattr(
        Project, "get_motor_collection", MagicMock(return_value=MagicMock())
    )
    return save


def _repository_project():
    return Project.model_construct(
        name="Demo",
        repository=RepositoryConfig(
            url="https://github.com/acme/app", branch="main"
        ),
        scan_config=ScanConfiguration(
            scan_mode=ScanMode.REPOSITORY,
            enabled_scanners=["bandit"],
        ),
        owner_id="owner-1",
        created_by="owner-1",
    )


@pytest.mark.asyncio
async def test_create_live_project_without_repository_records_authorization():
    service = ProjectService()
    request = ProjectCreateRequest(
        name="Live site",
        scan_config={
            "scan_mode": "live",
            "dast_target_url": "https://app.example.com/",
            "dast_authorized": True,
        },
    )
    with patch(
        "services.infrastructure.project_service.Project.find_one",
        new=AsyncMock(return_value=None),
    ):
        project = await service.create_project(request, "owner-1")

    assert project.repository is None
    assert project.scan_config.scan_mode == ScanMode.LIVE
    assert project.scan_config.enabled_scanners == ["nuclei", "zap"]
    assert project.scan_config.dast_authorized is True
    assert project.scan_config.dast_authorized_by == "owner-1"
    assert project.scan_config.dast_authorized_at is not None
    response = project.to_response_dict()
    assert response["repository"] is None
    assert response["scan_config"]["scan_mode"] == ScanMode.LIVE


@pytest.mark.asyncio
async def test_update_project_switches_from_repository_to_live_and_clears_repo(
    monkeypatch,
):
    from config import settings

    monkeypatch.setattr(settings, "dast_target_allowlist", "")
    service = ProjectService()
    project = _repository_project()
    monkeypatch.setattr(
        service, "get_project_by_id", AsyncMock(return_value=project)
    )
    monkeypatch.setattr(
        service, "user_has_permission", AsyncMock(return_value=True)
    )

    await service.update_project(
        "project-1",
        ProjectUpdateRequest(
            scan_config={
                "scan_mode": "live",
                "enabled_scanners": ["nuclei", "zap"],
                "dast_target_url": "https://app.example.com/",
                "dast_authorized": True,
            }
        ),
        "owner-1",
    )

    assert project.repository is None
    assert project.scan_config.scan_mode == ScanMode.LIVE
    assert project.scan_config.enabled_scanners == ["nuclei", "zap"]
    assert project.scan_config.dast_authorized is True
    assert project.scan_config.dast_authorized_by == "owner-1"
    assert project.scan_config.dast_authorized_at is not None


@pytest.mark.asyncio
async def test_update_full_target_requires_new_attestation(monkeypatch):
    from config import settings

    monkeypatch.setattr(settings, "dast_target_allowlist", "")
    service = ProjectService()
    project = _repository_project()
    project.scan_config = ScanConfiguration(
        scan_mode=ScanMode.FULL_ASSESSMENT,
        enabled_scanners=["bandit", "nuclei"],
        dast_target_url="https://app.example.com/",
        dast_authorized=True,
        dast_authorized_by="owner-1",
    )
    monkeypatch.setattr(
        service, "get_project_by_id", AsyncMock(return_value=project)
    )
    monkeypatch.setattr(
        service, "user_has_permission", AsyncMock(return_value=True)
    )

    with pytest.raises(HTTPException, match="authorization is required"):
        await service.update_project(
            "project-1",
            ProjectUpdateRequest(
                scan_config={
                    "dast_target_url": "https://other.example.com/",
                }
            ),
            "owner-1",
        )
    assert project.scan_config.dast_target_url == "https://app.example.com/"

    await service.update_project(
        "project-1",
        ProjectUpdateRequest(
            scan_config={
                "dast_target_url": "https://other.example.com/",
                "dast_authorized": True,
            }
        ),
        "owner-1",
    )
    assert project.scan_config.dast_target_url == "https://other.example.com/"
    assert project.scan_config.dast_authorized is True
    assert project.scan_config.dast_authorized_by == "owner-1"


@pytest.mark.asyncio
async def test_create_repository_project_does_not_require_dast_target():
    service = ProjectService()
    request = ProjectCreateRequest(
        name="Repo only",
        repository={"url": "https://github.com/acme/app"},
        scan_config={"enabled_scanners": ["bandit", "gitleaks"]},
    )
    with patch(
        "services.infrastructure.project_service.Project.find_one",
        new=AsyncMock(return_value=None),
    ):
        project = await service.create_project(request, "owner-1")

    assert project.scan_config.scan_mode == ScanMode.REPOSITORY
    assert project.scan_config.dast_target_url is None
    assert project.scan_config.dast_authorized is False
    assert project.scan_config.enabled_scanners == ["bandit", "gitleaks"]


def _live_project():
    return Project.model_construct(
        id="p1",
        name="Live site",
        repository=None,
        scan_config=ScanConfiguration(
            scan_mode=ScanMode.LIVE,
            enabled_scanners=["nuclei"],
            dast_target_url="https://app.example.com/",
            dast_authorized=True,
        ),
        owner_id="owner-1",
    )


def test_project_scan_request_must_match_stored_mode_target_and_auth():
    from routes.webhook import scan_operations

    project = _live_project()
    valid = ScanRequest(
        scan_mode="live",
        scan_types=["nuclei"],
        dast_target_url="https://app.example.com/",
        dast_authorized=True,
        project_id="p1",
    )
    scan_operations._verify_scan_request_matches_project(project, valid)

    wrong_target = ScanRequest(
        scan_mode="live",
        scan_types=["nuclei"],
        dast_target_url="https://other.example.com/",
        dast_authorized=True,
        project_id="p1",
    )
    with pytest.raises(HTTPException) as target_error:
        scan_operations._verify_scan_request_matches_project(
            project, wrong_target
        )
    assert target_error.value.status_code == 422

    project.scan_config.dast_authorized = False
    with pytest.raises(HTTPException) as auth_error:
        scan_operations._verify_scan_request_matches_project(project, valid)
    assert auth_error.value.status_code == 403
