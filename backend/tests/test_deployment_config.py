"""Deployment-facing configuration and MongoDB connection guards."""
import pytest

from config import Settings
from database import DatabaseManager, _mask_mongo_uri


def _settings(**overrides):
    base = dict(
        _env_file=None,
        mongodb_uri="mongodb://localhost:27017/onyx",
        secret_key="test-secret-key-" + "x" * 16,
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


def test_mask_mongo_uri_hides_password():
    masked = _mask_mongo_uri(
        "mongodb+srv://user:p%40ss@cluster.example/onyx?retryWrites=true"
    )

    assert masked == "mongodb+srv://user:***@cluster.example/onyx?retryWrites=true"
    assert "p%40ss" not in masked


def test_mask_mongo_uri_without_password_is_unchanged():
    uri = "mongodb://localhost:27017/onyx"

    assert _mask_mongo_uri(uri) == uri


def test_mask_mongo_uri_handles_multi_host_authority():
    masked = _mask_mongo_uri(
        "mongodb://user:p%40ss@h1.example:27017,h2.example:27018/onyx?replicaSet=rs0"
    )

    assert masked == (
        "mongodb://user:***@h1.example:27017,h2.example:27018/onyx?replicaSet=rs0"
    )
    assert "p%40ss" not in masked


@pytest.mark.parametrize(
    "option",
    ["tlsInsecure", "tlsAllowInvalidCertificates", "tlsAllowInvalidHostnames"],
)
@pytest.mark.asyncio
async def test_connect_rejects_insecure_tls_options(monkeypatch, option):
    monkeypatch.setenv(
        "MONGODB_URI",
        "mongodb+srv://user:pass@cluster.example/onyx"
        f"?retryWrites=true&{option}=true",
    )

    assert await DatabaseManager().connect() is False
