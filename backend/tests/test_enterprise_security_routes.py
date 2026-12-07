"""Authentication and request-shape tests for enterprise security routes."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app import app
from routes.dependencies import get_current_user


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _authenticated_client():
    user = SimpleNamespace(id="user-1", role="admin", status="active")
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app), user


def test_enterprise_security_requires_authentication():
    client = TestClient(app)

    for method, path in (
        ("get", "/api/enterprise-security/sbom/formats"),
        ("get", "/api/enterprise-security/trends/dashboard"),
        ("get", "/api/enterprise-security/vulnerabilities/cve/CVE-2024-0001"),
    ):
        response = getattr(client, method)(path)
        assert response.status_code in (401, 403), (path, response.status_code)


def test_authenticated_formats_endpoint_works():
    client, _ = _authenticated_client()

    response = client.get("/api/enterprise-security/sbom/formats")

    assert response.status_code == 200
    assert {item["id"] for item in response.json()["formats"]} == {"spdx", "cyclonedx"}


def test_sbom_generate_rejects_local_filesystem_paths():
    client, _ = _authenticated_client()

    response = client.post(
        "/api/enterprise-security/sbom/generate",
        json={"repository_path": "C:\\secrets", "format": "spdx"},
    )

    assert response.status_code == 422


def test_sbom_generate_clones_validated_repository_and_uses_service_signature(tmp_path):
    client, _ = _authenticated_client()
    clone_result = {
        "local_path": str(tmp_path),
        "repository_url": "https://github.com/example/repo",
        "branch": "main",
        "commit_hash": "abc123",
    }
    sbom_service = SimpleNamespace(generate_sbom=AsyncMock(return_value={"spdxVersion": "SPDX-2.3"}))

    with (
        patch(
            "routes.enterprise_security.sbom.repo_cloner.clone_repository",
            new=AsyncMock(return_value=clone_result),
        ) as clone,
        patch(
            "routes.enterprise_security.sbom.repo_cloner.cleanup_repository",
            new=AsyncMock(return_value=True),
        ) as cleanup,
        patch(
            "routes.enterprise_security.sbom.get_sbom_service",
            return_value=sbom_service,
        ),
    ):
        response = client.post(
            "/api/enterprise-security/sbom/generate",
            json={
                "repository_url": "https://github.com/example/repo",
                "format": "spdx",
                "include_dev_deps": True,
                "enrich_vulnerabilities": False,
            },
        )

    assert response.status_code == 200
    clone.assert_awaited_once()
    cleanup.assert_awaited_once_with(str(tmp_path))
    sbom_service.generate_sbom.assert_awaited_once()
    call = sbom_service.generate_sbom.await_args
    assert call.kwargs["project_path"] == str(tmp_path)
    assert call.kwargs["include_vulnerabilities"] is False
    assert call.kwargs["output_format"].value == "spdx-json"


def test_sbom_generate_requires_exactly_one_source():
    client, _ = _authenticated_client()

    response = client.post(
        "/api/enterprise-security/sbom/generate",
        json={"format": "spdx"},
    )

    assert response.status_code == 422


def test_sbom_generate_requires_source_when_two_are_supplied():
    client, _ = _authenticated_client()

    response = client.post(
        "/api/enterprise-security/sbom/generate",
        json={
            "repository_url": "https://github.com/example/repo",
            "project_id": "project-1",
            "format": "spdx",
        },
    )

    assert response.status_code == 422
