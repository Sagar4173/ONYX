"""Tests for HTML escaping in notification email templates."""

from unittest.mock import patch

import pytest

from services.notifications.service import EmailService
from services.notifications.templates import get_jinja_environment


class TestEmailTemplateEscaping:
    def test_jinja_environment_escapes_untrusted_values(self):
        environment = get_jinja_environment()
        template = environment.get_template("welcome")

        html = template.render(
            user_name='<script>alert("xss")</script>',
            dashboard_url="https://onyx.example.com/dashboard",
            platform_name="ONYX",
        )

        assert "<script>" not in html
        assert "&lt;script&gt;" in html


class TestScanCompletedEmailEscaping:
    @pytest.mark.asyncio
    async def test_escapes_project_and_finding_fields_but_keeps_finding_markup(self):
        service = EmailService()
        captured = {}

        async def capture_email(**kwargs):
            captured.update(kwargs)
            return True

        with patch.object(service, "send_email", new=capture_email):
            sent = await service.send_scan_completed_email(
                email="user@example.com",
                project_name='<script>alert("project")</script>\r\nBcc: attacker@example.com',
                scan_type="full",
                high_count=1,
                detailed_findings=[
                    {
                        "severity": "high",
                        "title": "<b>XSS in login</b>",
                        "description": '<script>alert("finding")</script>',
                        "file_path": "<img src=x onerror=alert(1)>",
                    }
                ],
            )

        assert sent is True
        html = captured["html_body"]
        assert "<script>" not in html
        assert "<img src=x" not in html
        assert "&lt;script&gt;" in html
        assert "&lt;b&gt;XSS in login&lt;/b&gt;" in html
        # The pre-built findings block is intentional HTML and must survive.
        assert '<table role="presentation"' in html
        assert "HIGH" in html
        assert "\r" not in captured["subject"]
        assert "\n" not in captured["subject"]


class TestWeeklyDigestEscaping:
    @pytest.mark.asyncio
    async def test_escapes_issue_titles_but_keeps_issue_markup(self):
        service = EmailService()
        captured = {}

        async def capture_email(**kwargs):
            captured.update(kwargs)
            return True

        with patch.object(service, "send_email", new=capture_email):
            sent = await service.send_weekly_digest_email(
                email="user@example.com",
                week_start="December 01",
                week_end="December 07",
                total_scans=3,
                total_vulnerabilities=1,
                resolved_count=0,
                critical_count=0,
                high_count=1,
                medium_count=0,
                low_count=0,
                top_issues=[
                    {
                        "severity": "high",
                        "title": '<img src=x onerror=alert("digest")>',
                    }
                ],
            )

        assert sent is True
        html = captured["html_body"]
        assert '<img src=x onerror' not in html
        assert "&lt;img src=x" in html
        assert '<table role="presentation"' in html
