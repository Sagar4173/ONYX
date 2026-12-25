"""Deployment-facing configuration and MongoDB connection guards."""
from tests.secret_fixtures import synthetic
import pytest

from config import Settings
from database import DatabaseManager


def _settings(**overrides):
    base = dict(
        _env_file=None,
        mongodb_uri="mongodb://localhost:27017/onyx",
        secret_key=synthetic("test-secret-key-", "x" * 16),
    )
    base.update(overrides)
    return Settings(**base)


def test_ml_and_docs_defaults_are_volume_safe(monkeypatch):
    monkeypatch.delenv("ML_ANOMALY_DB_PATH", raising=False)
    monkeypatch.delenv("ML_MODELS_PATH", raising=False)
    monkeypatch.delenv("ENABLE_DOCS", raising=False)

    s = _settings()

    assert s.ml_anomaly_db_path == "data/ml_anomaly_detection.db"
    assert s.ml_models_path == "data/ml_models"
    assert s.enable_docs is True


def test_ml_and_docs_env_overrides(monkeypatch):
    monkeypatch.setenv("ML_ANOMALY_DB_PATH", "data/custom-anomaly.db")
    monkeypatch.setenv("ML_MODELS_PATH", "data/custom-models")
    monkeypatch.setenv("ENABLE_DOCS", "false")

    s = _settings()

    assert s.ml_anomaly_db_path == "data/custom-anomaly.db"
    assert s.ml_models_path == "data/custom-models"
    assert s.enable_docs is False


@pytest.mark.parametrize(
    "option",
    ["tlsInsecure", "tlsAllowInvalidCertificates", "tlsAllowInvalidHostnames"],
)
@pytest.mark.asyncio
async def test_connect_rejects_insecure_tls_options(monkeypatch, caplog, option):
    monkeypatch.setenv(
        "MONGODB_URI",
        synthetic("mongodb+srv://", "user:", "pass", "@cluster.example/onyx")
        + f"?retryWrites=true&{option}=true",
    )

    with caplog.at_level("ERROR"):
        assert await DatabaseManager().connect() is False

    assert "pass@" not in caplog.text
    assert "mongodb+srv://" not in caplog.text


@pytest.mark.asyncio
async def test_connect_does_not_log_mongodb_uri(monkeypatch, caplog):
    monkeypatch.setenv(
        "MONGODB_URI",
        synthetic("mongodb+srv://", "user:", "pass", "@cluster.example/onyx"),
    )

    def unavailable(*args, **kwargs):
        raise RuntimeError(
            synthetic("driver rejected mongodb+srv://", "user:", "pass", "@cluster.example/onyx")
        )

    monkeypatch.setattr("database.AsyncIOMotorClient", unavailable)

    with caplog.at_level("INFO"):
        assert await DatabaseManager().connect() is False

    assert "pass@" not in caplog.text
    assert "cluster.example" not in caplog.text
    assert "RuntimeError" in caplog.text
