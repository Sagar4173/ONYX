from tests.secret_fixtures import synthetic

from config import Settings


def _settings(**overrides):
    values = {
        "_env_file": None,
        "mongodb_uri": "mongodb://localhost:27017/onyx",
        "secret_key": "x" * 32,
        "github_oauth_client_id": "",
        "github_oauth_client_secret": synthetic(),
        "github_oauth_redirect_uri": "",
    }
    values.update(overrides)
    return Settings(**values)


def test_oauth_is_unconfigured_when_any_field_is_missing():
    assert _settings().github_oauth_configured is False
    assert _settings(github_oauth_client_id="cid").github_oauth_configured is False
    assert _settings(
        github_oauth_client_id="cid",
        github_oauth_client_secret=synthetic("sec", "ret"),
    ).github_oauth_configured is False


def test_valid_https_redirect_uri_configures_oauth():
    settings = _settings(
        github_oauth_client_id="cid",
        github_oauth_client_secret=synthetic("sec", "ret"),
        github_oauth_redirect_uri="https://onyx.example.com/api/integrations/github/callback",
    )
    assert settings.github_oauth_configured is True


def test_invalid_redirect_uris_keep_oauth_unconfigured():
    for uri in [
        "/api/integrations/github/callback",
        synthetic("https://", "user:", "pass", "@onyx.example.com/api/integrations/github/callback"),
        "https://onyx.example.com/callback?x=1",
        "https://onyx.example.com/callback#frag",
    ]:
        settings = _settings(
            github_oauth_client_id="cid",
            github_oauth_client_secret=synthetic("sec", "ret"),
            github_oauth_redirect_uri=uri,
        )
        assert settings.github_oauth_configured is False


def test_production_requires_https_redirect_uri():
    settings = _settings(
        environment="production",
        github_oauth_client_id="cid",
        github_oauth_client_secret=synthetic("sec", "ret"),
        github_oauth_redirect_uri="http://localhost:8000/api/integrations/github/callback",
    )
    assert settings.github_oauth_configured is False
