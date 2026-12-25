"""Tests for credential scrubbing of client-visible error text."""
from tests.secret_fixtures import synthetic
import time

import pytest

from utils.scrub import scrub_text


class TestUrlUserinfo:
    def test_redacts_token_userinfo(self):
        result = scrub_text("clone failed: https://ghp_secret123456@github.com/owner/repo.git")
        assert "https://[REDACTED]@github.com/owner/repo.git" in result
        assert "ghp_secret123456" not in result

    def test_redacts_user_and_password_userinfo(self):
        result = scrub_text("clone failed: https://user:pass@example.com/owner/repo.git")
        assert result == "clone failed: https://[REDACTED]@example.com/owner/repo.git"

    def test_redacts_scp_style_credentials(self):
        result = scrub_text("clone failed: git@user:pass@github.com:owner/repo.git")
        assert "user:pass" not in result
        assert "git@[REDACTED]@github.com:owner/repo.git" in result

    def test_redacts_repeated_scp_userinfo(self):
        result = scrub_text("clone failed: git@a@b@github.com:owner/repo.git")
        assert "a@b" not in result
        assert "git@[REDACTED]@github.com:owner/repo.git" in result

    def test_redacts_protocol_relative_userinfo(self):
        result = scrub_text("clone failed: //user:pass@example.com/owner/repo.git")
        assert "user:pass" not in result
        assert "//[REDACTED]@example.com/owner/repo.git" in result

    def test_redacts_userinfo_with_multiple_at_signs(self):
        result = scrub_text(
            "clone failed: ssh://git@user:pass@github.com/owner/repo.git"
        )
        assert "user:pass" not in result
        assert "ssh://[REDACTED]@github.com/owner/repo.git" in result

    def test_redacts_password_before_scp_username(self):
        result = scrub_text(
            "clone failed: user:pass@git@github.com:owner/repo.git"
        )
        assert "user:pass" not in result
        assert "[REDACTED]@" in result


@pytest.mark.parametrize(
    "secret",
    [
        "ghp_abcdefghij1234567890",
        "ghs_abcdefghij1234567890",
        "gho_abcdefghij1234567890",
        "ghu_abcdefghij1234567890",
        synthetic("github_", "pat_", "abcdefghij", "1234567890"),
        synthetic("glpat-", "abcdefghij", "1234567890"),
        "sk-abcdefgh12345678",
        "AIzaABCDEFGHIJ1234567890",
        "Bearer abc.def-123",
        "Authorization: Basic dXNlcjpwYXNz",
    ],
)
def test_redacts_known_token_shapes(secret):
    result = scrub_text(f"provider error: {secret}")
    assert secret not in result
    assert "[REDACTED]" in result


@pytest.mark.parametrize(
    "url",
    [
        "https://x.test/repo?access_token=secret123",
        "https://x.test/repo?private_token=secret123&x=1",
        "https://x.test/repo?api_key=secret123",
        "https://x.test/repo?password=secret123",
        "https://x.test/repo?oauth_token=secret123",
        "https://x.test/repo?access-token=secret123",
        "https://x.test/repo?client_secret=secret123",
    ],
)
def test_redacts_query_credentials(url):
    result = scrub_text(url)
    assert "secret123" not in result
    assert "[REDACTED]" in result


def test_plain_text_unchanged():
    text = "Git clone failed - check repository access and try again"
    assert scrub_text(text) == text


def test_basic_authentication_prose_unchanged():
    text = "Basic authentication failed"
    assert scrub_text(text) == text


def test_capitalized_basic_prose_unchanged():
    text = "Basic Authentication failed"
    assert scrub_text(text) == text


def test_authorization_basic_short_token_redacted():
    assert (
        scrub_text("401 Authorization: Basic YTpi")
        == "401 Authorization: Basic [REDACTED]"
    )


@pytest.mark.parametrize(
    "text",
    [
        "Basic dXNlcjpwYXNz",
        "Basic ABCDEFGH",
        "Basic YTpi",
    ],
)
def test_redacts_unlabeled_basic_tokens(text):
    assert scrub_text(text) == "[REDACTED]"


def test_url_without_userinfo_unchanged():
    text = "https://github.com/owner/repo.git"
    assert scrub_text(text) == text


def test_bounds_length():
    assert len(scrub_text("a" * 1000)) == 300
    assert len(scrub_text("a" * 1000, limit=50)) == 50


def test_accepts_non_string_input():
    assert scrub_text(RuntimeError("boom")) == "boom"


def test_plain_email_unchanged():
    text = "Contact user@example.com for access"
    assert scrub_text(text) == text


def test_scp_username_without_credentials_unchanged():
    text = "git@github.com:owner/repo.git"
    assert scrub_text(text) == text

    refspec = "git@github.com:owner/repo@v1"
    assert scrub_text(refspec) == refspec


def test_redacts_scp_credentials_without_path_delimiter():
    result = scrub_text("git@user:pass@github.com")
    assert "user:pass" not in result
    assert "git@[REDACTED]@github.com" in result

    result = scrub_text("user:pass@github.com")
    assert "user:pass" not in result
    assert result == "[REDACTED]@github.com"


def test_pathological_scp_input_is_bounded_and_fast():
    started = time.monotonic()
    result = scrub_text("git@" + ("a@" * 1000) + "github.com:owner/repo.git")
    elapsed = time.monotonic() - started

    assert elapsed < 2.0
    assert "git@[REDACTED]@github.com:owner/repo.git" in result


def test_pathological_at_sign_input_is_bounded_and_fast():
    started = time.monotonic()
    result = scrub_text("https://" + ("a@" * 5000))
    elapsed = time.monotonic() - started

    assert elapsed < 2.0
    assert "[REDACTED]" in result


def test_url_like_input_without_at_sign_is_linear():
    started = time.monotonic()
    result = scrub_text("https://" + ("!" * 4000))
    elapsed = time.monotonic() - started

    assert elapsed < 2.0
    assert result.startswith("https://!!!")
    assert "[REDACTED]" not in result


def test_redacts_userinfo_in_multiple_urls():
    result = scrub_text("https://a:b@x.test and //c:d@y.test")

    assert "a:b" not in result
    assert "c:d" not in result
    assert "https://[REDACTED]@x.test" in result
    assert "//[REDACTED]@y.test" in result
