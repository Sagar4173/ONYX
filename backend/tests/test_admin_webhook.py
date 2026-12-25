from tests.secret_fixtures import synthetic

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app import app
from models.user import UserRole
from routes.dependencies import require_admin


@pytest.fixture(autouse=True)
def _admin_override():
    admin = MagicMock(id="admin-1", email="admin@example.com", role=UserRole.ADMIN)
    app.dependency_overrides[require_admin] = lambda: admin
    yield
    app.dependency_overrides.clear()


class TestWebhookStatus:
    def test_status_when_configured(self):
        from config import settings

        with patch.object(settings, "webhook_secret", synthetic("abcdef12", "34567890")):
            response = TestClient(app).get("/api/admin/webhook/status")

        assert response.status_code == 200
        body = response.json()
        assert body["configured"] is True
        assert body["secret_prefix"] == synthetic("abc", "def12")
        assert body["url"].endswith("/api/webhook/")
        # Never leak the full secret
        assert synthetic("abcdef12", "34567890") not in response.text

    def test_status_when_unconfigured(self):
        from config import settings

        with patch.object(settings, "webhook_secret", None):
            response = TestClient(app).get("/api/admin/webhook/status")

        assert response.status_code == 200
        body = response.json()
        assert body["configured"] is False
        assert body["secret_prefix"] is None


class TestWebhookRotate:
    def test_rotate_persists_new_secret_and_removes_old(self):
        from config import settings
        from routes.admin import webhook as webhook_admin

        old_lines = [
            "MONGODB_URI=mongodb://example",
            synthetic("WEBHOOK_", "SEC", "RET=", "oldsecret", "1234"),
            "GEMINI_API_KEY=xyz",
        ]
        saved: list = []

        with (
            patch.object(webhook_admin.runtime_env, "is_process_managed", return_value=False),
            patch.object(settings, "webhook_secret", synthetic("oldsecret", "1234")),
            patch.object(webhook_admin, "_load_env_lines", return_value=old_lines),
            patch.object(webhook_admin, "_save_env_lines", side_effect=saved.extend),
        ):
            response = TestClient(app).post("/api/admin/webhook/rotate")
            # Settings not mutated in-memory (restart applies it)
            assert settings.webhook_secret == synthetic("oldsecret", "1234")

        assert response.status_code == 200
        body = response.json()
        assert body["restart_required"] is True
        assert len(body["secret"]) == 64

        secret_lines = [line for line in saved if line.startswith("WEBHOOK_SECRET=")]
        assert len(secret_lines) == 1
        assert secret_lines[0] == f"WEBHOOK_SECRET={body['secret']}"
        # Existing keys untouched
        assert "MONGODB_URI=mongodb://example" in saved
        assert "GEMINI_API_KEY=xyz" in saved

    def test_rotate_returns_409_when_secret_is_environment_managed(self):
        from routes.admin import webhook as webhook_admin

        with (
            patch.object(webhook_admin.runtime_env, "is_process_managed", return_value=True),
            patch.object(webhook_admin, "_load_env_lines") as load_env,
            patch.object(webhook_admin, "_save_env_lines") as save_env,
        ):
            response = TestClient(app).post("/api/admin/webhook/rotate")

        assert response.status_code == 409
        assert "environment" in response.json()["detail"].lower()
        load_env.assert_not_called()
        save_env.assert_not_called()

    def test_rotate_returns_500_when_env_unwritable(self):
        from routes.admin import webhook as webhook_admin

        with (
            patch.object(webhook_admin.runtime_env, "is_process_managed", return_value=False),
            patch.object(webhook_admin, "_load_env_lines", return_value=[]),
            patch.object(
                webhook_admin,
                "_save_env_lines",
                side_effect=OSError("permission denied"),
            ),
        ):
            response = TestClient(app).post("/api/admin/webhook/rotate")

        assert response.status_code == 500
        assert "permission" in response.json()["detail"].lower()


class TestRuntimeEnvironmentSnapshot:
    def test_snapshot_records_empty_valued_variables(self, monkeypatch):
        import runtime_env

        monkeypatch.setattr(runtime_env, "_process_environment", frozenset())
        monkeypatch.setenv("ONYX_TEST_MANAGED_SECRET", "")
        runtime_env.snapshot()

        assert runtime_env.is_process_managed("ONYX_TEST_MANAGED_SECRET")
        # The snapshot is frozen: later changes do not alter it.
        monkeypatch.delenv("ONYX_TEST_MANAGED_SECRET")
        assert runtime_env.is_process_managed("ONYX_TEST_MANAGED_SECRET")

    def test_variable_added_after_snapshot_is_not_process_managed(self, monkeypatch):
        import runtime_env

        monkeypatch.setattr(runtime_env, "_process_environment", frozenset())
        runtime_env.snapshot()
        monkeypatch.setenv("ONYX_TEST_DOTENV_SECRET", "from-dotenv")

        assert not runtime_env.is_process_managed("ONYX_TEST_DOTENV_SECRET")
