from tests.secret_fixtures import synthetic
from database import DOCUMENT_MODELS
from models.github_oauth import GitHubConnection, GitHubOAuthState


def test_oauth_documents_are_registered():
    assert GitHubConnection in DOCUMENT_MODELS
    assert GitHubOAuthState in DOCUMENT_MODELS


def test_oauth_models_have_unique_and_ttl_indexes():
    connection_indexes = GitHubConnection.Settings.indexes
    state_indexes = GitHubOAuthState.Settings.indexes

    assert any(
        dict(index.document["key"]) == {"user_id": 1}
        and index.document.get("unique")
        for index in connection_indexes
    )
    assert any(
        dict(index.document["key"]) == {"state_hash": 1}
        and index.document.get("unique")
        for index in state_indexes
    )
    assert any(
        dict(index.document["key"]) == {"expires_at": 1}
        and index.document.get("expireAfterSeconds") == 0
        for index in state_indexes
    )


def test_token_fields_are_hidden_from_repr():
    connection = GitHubConnection.model_construct(
        user_id="user-1",
        github_user_id="42",
        login="octocat",
        encrypted_access_token=synthetic('enc:v', '1:acc', 'ess-c', 'ipher', 'text'),
        encrypted_refresh_token=synthetic('enc:v', '1:ref', 'resh-', 'ciphe', 'rtext'),
    )
    state = GitHubOAuthState.model_construct(
        state_hash="hash",
        user_id="user-1",
        return_to="/projects/new",
        encrypted_code_verifier="enc:v1:verifier-ciphertext",
        expires_at=connection.connected_at,
    )
    text = repr(connection) + repr(state)
    assert "access-ciphertext" not in text
    assert "refresh-ciphertext" not in text
    assert "verifier-ciphertext" not in text
