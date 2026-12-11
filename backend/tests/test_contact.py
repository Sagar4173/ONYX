"""Tests for the public contact form endpoint."""

from unittest.mock import AsyncMock, patch

import pytest

from config import settings
from utils.rate_limit import limiter


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    """Requests now share the TestClient IP unless a proxy is trusted."""
    limiter.reset()
    yield
    limiter.reset()


def _payload(**overrides):
    data = {
        "name": "Ada Lovelace",
        "email": "ada@example.com",
        "topic": "general",
        "message": "I would like to know more about repository scanning limits.",
    }
    data.update(overrides)
    return data


def _post(test_app, payload, ip):
    return test_app.post(
        "/api/contact",
        json=payload,
        headers={"X-Forwarded-For": ip},
    )


def test_contact_form_delivers_to_the_configured_inbox(test_app, monkeypatch):
    monkeypatch.setattr(settings, "contact_inbox", "support@ajuna.website")
    send = AsyncMock(return_value=True)

    with patch("routes.contact.email_service.send_email", send):
        response = _post(test_app, _payload(), "203.0.113.10")

    assert response.status_code == 202
    assert "on its way" in response.json()["message"]

    kwargs = send.await_args.kwargs
    assert kwargs["to_email"] == "support@ajuna.website"
    assert kwargs["reply_to"] == "ada@example.com"
    assert kwargs["subject"] == "[ONYX Contact] General question — Ada Lovelace"
    assert "Ada Lovelace" in kwargs["html_body"]
    assert "repository scanning limits" in kwargs["text_body"]


def test_contact_form_falls_back_to_email_from(test_app, monkeypatch):
    monkeypatch.setattr(settings, "contact_inbox", None)
    monkeypatch.setattr(settings, "email_from", "alerts@ajuna.website")
    send = AsyncMock(return_value=True)

    with patch("routes.contact.email_service.send_email", send):
        response = _post(test_app, _payload(), "203.0.113.11")

    assert response.status_code == 202
    assert send.await_args.kwargs["to_email"] == "alerts@ajuna.website"


def test_contact_form_discards_honeypot_submissions(test_app):
    send = AsyncMock(return_value=True)

    with patch("routes.contact.email_service.send_email", send):
        response = _post(test_app, _payload(company="spam.example"), "203.0.113.12")

    assert response.status_code == 202
    send.assert_not_awaited()


def test_contact_form_escapes_user_input_in_the_email(test_app, monkeypatch):
    monkeypatch.setattr(settings, "contact_inbox", "support@ajuna.website")
    send = AsyncMock(return_value=True)

    with patch("routes.contact.email_service.send_email", send):
        response = _post(
            test_app,
            _payload(
                name="Mallory <script>",
                message="Line one\n<b>bold</b> and a tag: <img src=x onerror=alert(1)>",
            ),
            "203.0.113.13",
        )

    assert response.status_code == 202
    html_body = send.await_args.kwargs["html_body"]
    assert "<script>" not in html_body
    assert "&lt;b&gt;bold&lt;/b&gt;" in html_body
    assert "Line one<br>" in html_body


def test_contact_form_rejects_short_messages(test_app):
    send = AsyncMock(return_value=True)

    with patch("routes.contact.email_service.send_email", send):
        response = _post(test_app, _payload(message="too short"), "203.0.113.14")

    assert response.status_code == 422
    send.assert_not_awaited()


def test_contact_form_rejects_invalid_email(test_app):
    send = AsyncMock(return_value=True)

    with patch("routes.contact.email_service.send_email", send):
        response = _post(test_app, _payload(email="not-an-email"), "203.0.113.15")

    assert response.status_code == 422
    send.assert_not_awaited()


def test_contact_form_reports_delivery_failure(test_app, monkeypatch):
    monkeypatch.setattr(settings, "contact_inbox", "support@ajuna.website")
    send = AsyncMock(return_value=False)

    with patch("routes.contact.email_service.send_email", send):
        response = _post(test_app, _payload(), "203.0.113.16")

    assert response.status_code == 502


def test_contact_form_is_unavailable_without_an_inbox(test_app, monkeypatch):
    monkeypatch.setattr(settings, "contact_inbox", None)
    monkeypatch.setattr(settings, "email_from", None)
    send = AsyncMock(return_value=True)

    with patch("routes.contact.email_service.send_email", send):
        response = _post(test_app, _payload(), "203.0.113.17")

    assert response.status_code == 503
    send.assert_not_awaited()
