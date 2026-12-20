from services.infrastructure.category_suggestion import suggest_category


def test_infrastructure_rule_matches_language_and_topic():
    suggestion = suggest_category(
        name="platform",
        description="Deployment modules",
        language="HCL",
        topics=["terraform"],
    )

    assert suggestion is not None
    assert suggestion.category == "infrastructure"
    assert suggestion.label == "Infrastructure"
    assert "language HCL" in suggestion.reason
    assert "topic terraform" in suggestion.reason


def test_microservice_rule_matches_topic_and_description():
    suggestion = suggest_category(
        name="ledger",
        description="Core microservices for billing",
        language="Go",
        topics=["Service-Mesh"],
    )

    assert suggestion.category == "microservice"
    assert "topic service-mesh" in suggestion.reason
    assert "repository description mentions microservices" in suggestion.reason


def test_mobile_rule_matches_language():
    suggestion = suggest_category(
        name="companion",
        description="Client app",
        language="Kotlin",
        topics=[],
    )

    assert suggestion.category == "mobile_application"
    assert suggestion.label == "Mobile Application"
    assert "language Kotlin" in suggestion.reason


def test_library_rule_matches_topic_and_description():
    suggestion = suggest_category(
        name="payments-kit",
        description="SDK for payments",
        language="TypeScript",
        topics=["npm"],
    )

    assert suggestion.category == "library"
    assert suggestion.label == "Library/Package"
    assert "topic npm" in suggestion.reason
    assert "repository description mentions sdk" in suggestion.reason


def test_api_service_rule_matches_framework_description():
    suggestion = suggest_category(
        name="orders",
        description="REST API service built with FastAPI",
        language="Python",
        topics=[],
    )

    assert suggestion.category == "api_service"
    assert suggestion.label == "API Service"
    assert "rest api" in suggestion.reason
    assert "fastapi" in suggestion.reason


def test_web_application_rule_matches_topic():
    suggestion = suggest_category(
        name="portal",
        description="Customer dashboard",
        language="JavaScript",
        topics=["React"],
    )

    assert suggestion.category == "web_application"
    assert suggestion.label == "Web Application"
    assert "topic react" in suggestion.reason


def test_repository_name_suffix_cue_is_last_resort():
    suggestion = suggest_category(
        name="billing-api",
        description="Payments",
        language="Go",
        topics=[],
    )

    assert suggestion.category == "api_service"
    assert suggestion.reason == "Suggested from repository name suffix -api"


def test_earlier_rule_wins_when_multiple_signals_match():
    suggestion = suggest_category(
        name="thing-webapp",
        description="REST API for dashboards",
        language="HCL",
        topics=["react"],
    )

    assert suggestion.category == "infrastructure"
    assert "language HCL" in suggestion.reason
    assert "topic react" not in suggestion.reason


def test_no_clear_signal_returns_none():
    suggestion = suggest_category(
        name="misc",
        description="Assorted utilities",
        language="C",
        topics=[],
    )

    assert suggestion is None


def test_suggestion_serializes_expected_shape():
    suggestion = suggest_category(
        name="portal",
        description="Customer dashboard",
        language="TypeScript",
        topics=["react"],
    )

    payload = suggestion.to_dict()
    assert set(payload) == {"category", "custom_category", "label", "reason"}
    assert payload["category"] == "web_application"
    assert payload["custom_category"] is None
    assert payload["label"] == "Web Application"
    assert payload["reason"].startswith("Suggested from ")
