from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

COMPLIANCE_GET_PATHS = [
    "/api/enterprise/compliance/frameworks",
    "/api/enterprise/compliance/assessments",
    "/api/enterprise/compliance/framework-summary",
    "/api/enterprise/compliance/project/project-1/assessments",
    "/api/enterprise/compliance/trend/project-1/soc2",
    "/api/enterprise/compliance/assessments/assessment-1/export",
]

COMPLIANCE_POST_PATHS = [
    "/api/enterprise/compliance/assess",
    "/api/enterprise/compliance/report",
    "/api/enterprise/compliance/assessments",
]


def _client():
    with patch("database.db_manager") as mock_db:
        mock_db.connected = True
        mock_db.db = MagicMock()
        with patch("app.init_database", new_callable=AsyncMock):
            with patch("app.close_database", new_callable=AsyncMock):
                from app import app

                return TestClient(app)


def test_compliance_read_endpoints_require_authentication():
    client = _client()

    for path in COMPLIANCE_GET_PATHS:
        response = client.get(path)
        assert response.status_code == 401, (path, response.status_code)

    for path in COMPLIANCE_POST_PATHS:
        response = client.post(path, json={})
        assert response.status_code == 401, (path, response.status_code)


def test_compliance_auth_dependency_can_be_authenticated():
    from app import app
    from routes.enterprise import get_current_user

    client = _client()
    app.dependency_overrides[get_current_user] = lambda: object()

    try:
        response = client.get("/api/enterprise/compliance/frameworks")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
