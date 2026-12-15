"""Model registration and defaults for the secret response workflow."""

from database import DOCUMENT_MODELS
from models.secret_history import (
    MAX_RESPONSE_EVENTS,
    SecretRecord,
    SecretResponse,
    SecretResponseStatus,
    SecretTrendPoint,
)


def test_secret_documents_are_registered_with_beanie():
    assert SecretRecord in DOCUMENT_MODELS
    assert SecretResponse in DOCUMENT_MODELS
    assert SecretTrendPoint in DOCUMENT_MODELS


def test_response_status_values():
    assert {status.value for status in SecretResponseStatus} == {
        "needs_review",
        "confirmed",
        "rotated",
        "false_positive",
        "accepted_risk",
    }


def test_response_defaults():
    fields = SecretResponse.model_fields

    assert fields["status"].default == SecretResponseStatus.NEEDS_REVIEW
    assert fields["owner"].default is None
    assert fields["revision"].default == 0
    assert fields["events"].default_factory() == []


def test_event_cap_is_bounded():
    assert MAX_RESPONSE_EVENTS == 100


def test_secret_record_has_project_identity_fields():
    fields = SecretRecord.model_fields

    assert fields["project_id"].default is None
    assert fields["user_id"].default is None
    assert fields["rule_id"].default == ""
    assert fields["scanner"].default == ""
