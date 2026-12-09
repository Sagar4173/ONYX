"""Tests for branded assets in notification email templates.

Email clients strip webfonts and inline SVG, so the header lockup (ring +
Instrument Serif wordmark + tagline) ships as a single hosted raster image.
These tests keep the header from silently regressing to styled text.
"""

import re

from services.notifications.templates.base_template import get_base_template


def _render(**overrides):
    kwargs = {
        "title": "Contact Form — ONYX",
        "header_label": "Contact form",
        "header_subtitle": "General question",
        "content": "<p>Body</p>",
    }
    kwargs.update(overrides)
    return get_base_template(**kwargs)


class TestEmailBrandLockup:
    def test_header_references_the_hosted_lockup(self):
        html = _render()

        match = re.search(r'<img[^>]+src="([^"]*email-lockup\.png)"', html)

        assert match is not None, "email header should use the hosted brand lockup"
        assert match.group(1).startswith("http"), "the src must be absolute for email clients"
        assert 'alt="ONYX' in html, "alt text is the fallback when images are blocked"

    def test_header_lockup_is_sized_for_retina(self):
        html = _render()

        # The PNG is 3x, so the display box must be an explicit smaller size,
        # otherwise clients render it at its intrinsic 593px width.
        assert 'width="197"' in html
        assert 'height="60"' in html

    def test_header_does_not_rebuild_the_lockup_from_text(self):
        html = _render()

        # The old header drew a letter "O" in a box next to a letter-spaced "ONYX".
        assert "line-height: 36px" not in html
        assert "letter-spacing: 0.28em" not in html
