from fastapi.testclient import TestClient

from app import app

EXPECTED_SCANNERS = ["sast", "secrets", "dependency"]
EXPECTED_CATEGORIES = [
    "web_application",
    "mobile_application",
    "api_service",
    "infrastructure",
    "microservice",
    "library",
    "other",
]


def test_project_templates_use_all_repository_scanners_for_every_category():
    response = TestClient(app).get("/api/projects/templates")

    assert response.status_code == 200
    categories = response.json()["categories"]
    assert [category["value"] for category in categories] == EXPECTED_CATEGORIES
    for category in categories:
        assert category["default_scanners"] == EXPECTED_SCANNERS
