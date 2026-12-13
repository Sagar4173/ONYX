"""Tests for outbound message headers and the plain-text alternative."""

from email import message_from_string
from unittest.mock import patch

from config import settings
from services.notifications.service import EmailService


def _service():
    service = EmailService()
    service.email_from = "alerts@example.com"
    service.email_from_name = "ONYX"
    return service


def _parts(message):
    text = message.get_payload(0).get_payload(decode=True).decode("utf-8")
    html = message.get_payload(1).get_payload(decode=True).decode("utf-8")
    return text, html


def test_transactional_message_is_not_marked_bulk():
    with patch.object(settings, "frontend_url", "https://onyx.example.com"):
        message = _service()._build_message(
            "user@example.com",
            "Reset your password",
            '<p>Use the button below.</p><a href="https://onyx.example.com/reset?t=abc">Reset Password</a>',
        )

    assert message["Precedence"] is None
    assert message["Reply-To"] == message["From"]
    assert message["Message-ID"]
    assert message["Date"]
    assert message["List-Unsubscribe"] == "<https://onyx.example.com/settings?tab=notifications>"


def test_plain_text_part_keeps_link_targets_and_line_breaks():
    with patch.object(settings, "frontend_url", "https://onyx.example.com"):
        message = _service()._build_message(
            "user@example.com",
            "Verify your email",
            '<p>Hello &amp; welcome.</p><p><a href="https://onyx.example.com/verify?t=abc">Verify Email Address</a></p>',
        )

    text, html = _parts(message)
    assert "<p>" not in text
    assert "Hello & welcome." in text
    assert "Verify Email Address (https://onyx.example.com/verify?t=abc)" in text
    assert "\n" in text
    assert "<p>Hello &amp; welcome.</p>" in html


def test_message_round_trips_through_the_email_parser():
    with patch.object(settings, "frontend_url", "https://onyx.example.com"):
        message = _service()._build_message("user@example.com", "Subject", "<p>Body</p>")

    parsed = message_from_string(message.as_string())
    assert parsed.get_content_type() == "multipart/alternative"
    assert parsed["Subject"] == "Subject"
    assert parsed.get_payload(0).get_content_type() == "text/plain"
    assert parsed.get_payload(1).get_content_type() == "text/html"


def test_plain_text_ignores_script_and_style_content():
    text = _service()._html_to_text(
        "<style>.hidden { color: red; }</style>"
        "<p>Visible body</p>"
        "<script>stealCredentials()</script>"
    )

    assert "Visible body" in text
    assert "stealCredentials" not in text
    assert "color: red" not in text


def test_reply_to_can_point_at_the_sender():
    with patch.object(settings, "frontend_url", "https://onyx.example.com"):
        message = _service()._build_message(
            "support@example.com",
            "New contact message",
            "<p>Body</p>",
            reply_to="visitor@example.com",
        )

    assert "visitor@example.com" in message["Reply-To"]
    assert "visitor@example.com" not in message["From"]
