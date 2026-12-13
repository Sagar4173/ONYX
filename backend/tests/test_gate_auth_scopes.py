"""Tests for API-token scope rules on gate endpoints."""
from unittest.mock import MagicMock

from routes.auth.api_tokens import ALLOWED_API_TOKEN_SCOPES
from services.auth.auth_service import _allowed_api_token_scopes


def _request(path: str, method: str):
    request = MagicMock()
    request.url.path = path
    request.method = method
    return request


def test_post_gate_requires_write_scope():
    assert _allowed_api_token_scopes(
        _request("/api/ci/gate", "POST")
    ) == ("write:gate",)


def test_get_gate_accepts_read_or_write_scope():
    assert _allowed_api_token_scopes(
        _request("/api/ci/gate/gate-1", "GET")
    ) == ("read:gate", "write:gate")


def test_get_gate_sarif_accepts_read_or_write_scope():
    assert _allowed_api_token_scopes(
        _request("/api/ci/gate/gate-1/sarif", "GET")
    ) == ("read:gate", "write:gate")


def test_unrelated_paths_are_still_rejected():
    assert _allowed_api_token_scopes(_request("/api/other", "GET")) is None


def test_token_creation_allows_the_gate_scopes():
    assert "read:gate" in ALLOWED_API_TOKEN_SCOPES
    assert "write:gate" in ALLOWED_API_TOKEN_SCOPES


def test_github_routes_are_not_available_to_api_tokens():
    for path, method in (
        ("/api/github/webhook", "POST"),
        ("/api/github/gate-config/project-1", "GET"),
        ("/api/github/gate-config/project-1", "PUT"),
        ("/api/github/installations", "GET"),
        ("/api/github/installations/sync", "POST"),
    ):
        assert _allowed_api_token_scopes(_request(path, method)) is None


def test_jira_routes_are_not_available_to_api_tokens():
    for path, method in (
        ("/api/integrations/jira", "GET"),
        ("/api/integrations/jira", "PUT"),
        ("/api/integrations/jira", "DELETE"),
        ("/api/integrations/jira/test", "POST"),
        ("/api/integrations/jira/issues", "GET"),
        ("/api/integrations/jira/issues", "POST"),
    ):
        assert _allowed_api_token_scopes(_request(path, method)) is None
