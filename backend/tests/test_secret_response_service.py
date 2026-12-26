"""Response validation and timeline behavior for leaked secrets."""
from tests.secret_fixtures import synthetic

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from models.secret_history import (
    SecretResponseAction,
    SecretResponseEvent,
    SecretResponseStatus,
)
from services.scanning.secrets import secret_response_service as module
from services.scanning.secrets.secret_response_service import (
    SecretResponseService,
    clean_note,
    clean_owner,
    clean_reference,
    validate_transition,
)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (SecretResponseStatus.NEEDS_REVIEW, SecretResponseStatus.CONFIRMED),
        (SecretResponseStatus.NEEDS_REVIEW, SecretResponseStatus.FALSE_POSITIVE),
        (SecretResponseStatus.NEEDS_REVIEW, SecretResponseStatus.ACCEPTED_RISK),
        (SecretResponseStatus.CONFIRMED, SecretResponseStatus.ROTATED),
        (SecretResponseStatus.CONFIRMED, SecretResponseStatus.FALSE_POSITIVE),
        (SecretResponseStatus.CONFIRMED, SecretResponseStatus.ACCEPTED_RISK),
        (SecretResponseStatus.CONFIRMED, SecretResponseStatus.NEEDS_REVIEW),
        (SecretResponseStatus.ROTATED, SecretResponseStatus.NEEDS_REVIEW),
        (SecretResponseStatus.FALSE_POSITIVE, SecretResponseStatus.NEEDS_REVIEW),
        (SecretResponseStatus.ACCEPTED_RISK, SecretResponseStatus.NEEDS_REVIEW),
    ],
)
def test_valid_transitions(current, target):
    validate_transition(current, target, has_evidence=False)


def test_invalid_transition_is_rejected():
    with pytest.raises(HTTPException) as exc_info:
        validate_transition(
            SecretResponseStatus.NEEDS_REVIEW,
            SecretResponseStatus.ROTATED,
            has_evidence=True,
        )

    assert exc_info.value.status_code == 422


def test_same_status_requires_evidence():
    with pytest.raises(HTTPException) as exc_info:
        validate_transition(
            SecretResponseStatus.CONFIRMED,
            SecretResponseStatus.CONFIRMED,
            has_evidence=False,
        )

    assert exc_info.value.status_code == 422
    validate_transition(
        SecretResponseStatus.CONFIRMED,
        SecretResponseStatus.CONFIRMED,
        has_evidence=True,
    )


def test_note_is_trimmed_and_normalized():
    assert clean_note("  line one\r\nline two  ") == "line one\nline two"


def test_note_length_and_control_characters_are_rejected():
    with pytest.raises(HTTPException):
        clean_note("x" * (module.MAX_NOTE_LENGTH + 1))
    with pytest.raises(HTTPException):
        clean_note("bad\x00note")


@pytest.mark.parametrize(
    "value",
    [
        synthetic("AKIA", "IOSFODNN7", "EXAMPLE"),
        synthetic("ghp_", "abcdefgh", "ijklmnop", "qrstuvwx", "yz012345", "6789"),
        synthetic("sk_", "live_", "abcdefgh", "ijklmnop"),
        synthetic("xoxb-", "1234567890", "-abcdefghij"),
        synthetic("-----BEGIN ", "RSA PRIVATE ", "KEY-----"),
    ],
)
def test_notes_reject_obvious_credential_values(value):
    with pytest.raises(HTTPException) as exc_info:
        clean_note(value)
    assert exc_info.value.status_code == 422


def test_owner_is_collapsed_and_bounded():
    assert clean_owner("  Platform\n  Team  ") == "Platform Team"
    with pytest.raises(HTTPException):
        clean_owner("x" * (module.MAX_OWNER_LENGTH + 1))


def test_reference_requires_http_url():
    assert clean_reference(" https://example.com/evidence/1 ") == "https://example.com/evidence/1"
    with pytest.raises(HTTPException):
        clean_reference("javascript:alert(1)")
    with pytest.raises(HTTPException):
        clean_reference("/relative/path")
    with pytest.raises(HTTPException):
        clean_reference(synthetic("https://", "user:", "pass", "@example.com/evidence"))


def test_reference_rejects_embedded_credentials_in_query():
    with pytest.raises(HTTPException):
        clean_reference("https://example.com/evidence?token=abc123")


def _fake_actor():
    return SimpleNamespace(id="user-1", full_name="Test User", username="tester")


def _fake_record():
    return SimpleNamespace(id="record-1")


@pytest.mark.asyncio
async def test_record_response_creates_document(monkeypatch):
    inserted = []

    class FakeResponse:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)
            self.id = "response-1"

        async def insert(self):
            inserted.append(self)

    monkeypatch.setattr(module, "SecretResponse", FakeResponse)

    service = SecretResponseService()
    service.get_for_record = AsyncMock(return_value=None)
    response = await service.record_response(
        record=_fake_record(),
        project_id="project-1",
        actor=_fake_actor(),
        status=SecretResponseStatus.CONFIRMED,
        note="Confirmed by platform team",
    )

    assert response.status == SecretResponseStatus.CONFIRMED
    assert response.secret_record_id == synthetic('recor', 'd-1')
    assert response.project_id == "project-1"
    assert response.events[0].action == SecretResponseAction.CONFIRMED
    assert response.events[0].from_status == SecretResponseStatus.NEEDS_REVIEW
    assert response.events[0].to_status == SecretResponseStatus.CONFIRMED
    assert inserted == [response]


@pytest.mark.asyncio
async def test_record_response_requires_note_for_terminal_state(monkeypatch):
    class FakeResponse:
        pass

    monkeypatch.setattr(module, "SecretResponse", FakeResponse)
    service = SecretResponseService()
    service.get_for_record = AsyncMock(return_value=None)

    with pytest.raises(HTTPException) as exc_info:
        await service.record_response(
            record=_fake_record(),
            project_id="project-1",
            actor=_fake_actor(),
            status=SecretResponseStatus.ACCEPTED_RISK,
        )

    assert exc_info.value.status_code == 422


@pytest.mark.asyncio
async def test_record_response_updates_with_revision_guard(monkeypatch):
    current = SimpleNamespace(
        id="response-1",
        status=SecretResponseStatus.CONFIRMED,
        revision=2,
        owner=None,
        note="confirmed",
        reference=None,
    )
    updated = SimpleNamespace(
        id="response-1",
        secret_record_id=synthetic('recor', 'd-1'),
        project_id="project-1",
        status=SecretResponseStatus.ROTATED,
        revision=3,
        owner="Test User",
        note="Rotated in AWS IAM",
        reference=None,
        events=[],
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
        updated_by_name="Test User",
    )
    collection = MagicMock()
    collection.update_one = AsyncMock(return_value=SimpleNamespace(matched_count=1))

    class FakeResponse:
        get = AsyncMock(return_value=updated)
        get_motor_collection = staticmethod(lambda: collection)

    monkeypatch.setattr(module, "SecretResponse", FakeResponse)
    service = SecretResponseService()
    service.get_for_record = AsyncMock(return_value=current)

    response = await service.record_response(
        record=_fake_record(),
        project_id="project-1",
        actor=_fake_actor(),
        status=SecretResponseStatus.ROTATED,
        note="Rotated in AWS IAM",
    )

    assert response is updated
    filter_doc, update_doc = collection.update_one.await_args.args
    assert filter_doc == {"_id": "response-1", "revision": 2}
    assert update_doc["$set"]["status"] == "rotated"
    assert update_doc["$inc"] == {"revision": 1}
    pushed = update_doc["$push"]["events"]
    assert pushed["$slice"] == -module.MAX_RESPONSE_EVENTS
    assert pushed["$each"][0]["action"] == "rotated"


@pytest.mark.asyncio
async def test_record_response_conflict_returns_409(monkeypatch):
    current = SimpleNamespace(
        id="response-1",
        status=SecretResponseStatus.CONFIRMED,
        revision=2,
        owner=None,
        note="confirmed",
        reference=None,
    )
    collection = MagicMock()
    collection.update_one = AsyncMock(return_value=SimpleNamespace(matched_count=0))

    class FakeResponse:
        get_motor_collection = staticmethod(lambda: collection)

    monkeypatch.setattr(module, "SecretResponse", FakeResponse)
    service = SecretResponseService()
    service.get_for_record = AsyncMock(return_value=current)

    with pytest.raises(HTTPException) as exc_info:
        await service.record_response(
            record=_fake_record(),
            project_id="project-1",
            actor=_fake_actor(),
            status=SecretResponseStatus.ROTATED,
            note="Rotated in AWS IAM",
        )

    assert exc_info.value.status_code == 409


def test_serialize_includes_events_only_when_requested():
    event = SecretResponseEvent(
        action=SecretResponseAction.CONFIRMED,
        actor_name="Test User",
        to_status=SecretResponseStatus.CONFIRMED,
    )
    response = SimpleNamespace(
        secret_record_id=synthetic('recor', 'd-1'),
        project_id="project-1",
        status=SecretResponseStatus.CONFIRMED,
        owner=None,
        note="confirmed",
        reference=None,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
        updated_by_name="Test User",
        revision=1,
        events=[event],
    )
    service = SecretResponseService()

    summary = service.serialize(response)
    detail = service.serialize(response, include_events=True)

    assert "events" not in summary
    assert detail["events"][0]["action"] == "confirmed"


def test_default_payload_is_needs_review():
    payload = SecretResponseService().default_payload("record-1")
    assert payload["status"] == "needs_review"
    assert payload["events"] == []
