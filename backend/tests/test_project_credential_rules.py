from tests.secret_fixtures import literal
from tests.secret_fixtures import synthetic

import pytest
from pydantic import ValidationError

from models.base import ProjectCategory
from models.project import (
    CredentialSource,
    Project,
    ProjectCreateRequest,
    ProjectUpdateRequest,
    RepositoryConfig,
    RepositoryConfigResponse,
)


def _valid_create(**overrides):
    payload = {
        "name": "Demo",
        "repository": {"url": "https://github.com/acme/demo"},
    }
    payload.update(overrides)
    return ProjectCreateRequest(**payload)


def test_legacy_plaintext_token_derives_token_credential_source():
    repo = RepositoryConfig(
        url="https://github.com/acme/demo", access_token=synthetic('legac', 'y-tok', 'en')
    )

    assert repo.effective_credential_source() == CredentialSource.TOKEN
    assert repo.has_saved_token() is True


def test_connection_source_has_no_saved_token():
    repo = RepositoryConfig(
        url="https://github.com/acme/demo",
        credential_source=CredentialSource.GITHUB_CONNECTION,
    )

    assert repo.effective_credential_source() == CredentialSource.GITHUB_CONNECTION
    assert repo.has_saved_token() is False


def test_clean_custom_category_collapses_whitespace_and_rejects_bad_values():
    request = _valid_create(
        category="other", custom_category="  Internal   Tools  "
    )
    assert request.custom_category == "Internal Tools"

    with pytest.raises(ValidationError, match="1-50 characters"):
        _valid_create(category="other", custom_category="   ")
    with pytest.raises(ValidationError, match="1-50 characters"):
        _valid_create(category="other", custom_category="x" * 51)
    with pytest.raises(ValidationError, match="1-50 characters"):
        _valid_create(category="other", custom_category="bad\nname")


def test_credential_controls_are_mutually_exclusive():
    with pytest.raises(ValidationError, match="Choose either"):
        _valid_create(
            access_token=synthetic('token'),
            use_github_connection=True,
            repository={"url": "https://github.com/acme/demo", "access_token": literal(None)},
        )
    with pytest.raises(ValidationError, match="Choose one credential change"):
        ProjectUpdateRequest(
            clear_credential=True,
            access_token=synthetic('token'),
        )


def test_embedded_url_credentials_are_rejected():
    with pytest.raises(ValidationError, match="must not embed credentials"):
        _valid_create(repository={"url": synthetic("https://", "user:", "pass", "@github.com/acme/demo")})


def test_legacy_repository_access_token_remains_accepted():
    request = _valid_create(
        repository={
            "url": "https://github.com/acme/demo",
            "access_token": synthetic('legac', 'y-bod', 'y-tok', 'en'),
        }
    )
    assert request.repository.access_token == synthetic('legac', 'y-bod', 'y-tok', 'en')


def test_response_dict_redacts_token_and_reports_source():
    project = Project.model_construct(
        name="Demo",
        repository=RepositoryConfig(
            url="https://github.com/acme/demo",
            access_token=synthetic('plain', 'text-', 'secre', 't'),
            credential_source=CredentialSource.TOKEN,
        ),
        owner_id="user-1",
        created_by="user-1",
        custom_category="Internal Tools",
    )
    data = project.to_response_dict()

    assert data["custom_category"] == "Internal Tools"
    assert data["repository"]["credential_source"] == CredentialSource.TOKEN
    assert data["repository"]["has_saved_token"] is True
    assert "access_token" not in data["repository"]
    assert "plaintext-secret" not in repr(data)


def test_response_models_exclude_access_token():
    fields = RepositoryConfigResponse.model_fields
    assert "access_token" not in fields
    assert "credential_source" in fields
    assert "has_saved_token" in fields
