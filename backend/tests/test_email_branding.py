"""Tests for branded assets in notification email templates.

Email clients strip webfonts and inline SVG, so the header lockup (ring +
Instrument Serif wordmark + tagline) ships as a single hosted raster image.
These tests keep the header from silently regressing to styled text.
"""

import hashlib
import re
import struct
from pathlib import Path

from services.notifications.templates.base_template import (
    EMAIL_LOCKUP_VERSION,
    get_base_template,
)

EMAIL_LOCKUP = Path(__file__).resolve().parents[2] / "frontend" / "public" / "email-lockup.png"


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

        match = re.search(
            r'<img[^>]+src="([^"]*email-lockup\.png(?:\?v=(?P<version>[0-9a-f]+))?)"',
            html,
        )

        assert match is not None, "email header should use the hosted brand lockup"
        assert match.group(1).startswith("http"), "the src must be absolute for email clients"
        assert match.group("version") == EMAIL_LOCKUP_VERSION
        assert 'alt="ONYX' in html, "alt text is the fallback when images are blocked"

    def test_header_lockup_is_sized_for_retina(self):
        html = _render()

        # The PNG is 3x, so the display box must be an explicit smaller size,
        # otherwise clients render it at its intrinsic 591px width.
        assert 'width="197"' in html
        assert 'height="60"' in html

    def test_hosted_lockup_is_the_three_x_asset(self):
        data = EMAIL_LOCKUP.read_bytes()

        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])

        # 197x60 display box at 3x. The header references these dimensions, so a
        # regenerated asset that changes size would blur in every email client.
        assert (width, height) == (591, 180)

        # The URL cache-buster is derived from the bytes; a regenerated lockup
        # must be published at a new URL instead of leaving stale CDN copies.
        assert hashlib.sha256(data).hexdigest().startswith(EMAIL_LOCKUP_VERSION)

    def test_header_does_not_rebuild_the_lockup_from_text(self):
        html = _render()

        # The old header drew a letter "O" in a box next to a letter-spaced "ONYX".
        assert "line-height: 36px" not in html
        assert "letter-spacing: 0.28em" not in html
