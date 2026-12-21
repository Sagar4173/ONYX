"""Scrub credential-looking substrings from error and log text."""
import re
from typing import Any

from onyx_cli.url_redaction import SENSITIVE_QUERY_PARAM_RE

# These patterns deliberately avoid nested quantifiers. URL userinfo and SCP
# forms are handled by linear token parsers below.
_AUTH_BASIC_RE = re.compile(
    r"(Authorization:\s*Basic\s+)[A-Za-z0-9+/]{4,}={0,2}", re.IGNORECASE
)
_SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_\-]{8,}|AIza[A-Za-z0-9_\-]{10,}|Bearer\s+[A-Za-z0-9._\-]+|"
    r"Basic\s+(?=[A-Za-z0-9+/]*[0-9+/=A-Z])[A-Za-z0-9+/]{4,}={0,2}"
    r"(?=$|[\n\"'()\[\]{}.,;:])|"
    r"gh[pousr]_[A-Za-z0-9]{10,}|"
    r"github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_\-]{10,})"
)

# Error text is diagnostic, not a document. Bound the input before running the
# regexes so a malicious upstream payload cannot force polynomial backtracking.
_MAX_SCRUB_CHARS = 4000


def _redact_scp_token(token: str) -> str:
    """Redact credentials from a single SCP-like repository token.

    Scan right-to-left for an ``@`` followed by a host segment. A prefix is
    only treated as credentials when it contains a password colon or another
    ``@``, so ``git@github.com:owner/repo`` and ordinary e-mail addresses are
    left unchanged. The scan is linear and performs no regex backtracking.
    """
    if "://" in token or "@" not in token:
        return token

    for at_index in range(len(token) - 1, -1, -1):
        if token[at_index] != "@":
            continue
        host_start = at_index + 1
        host_end = host_start
        while host_end < len(token) and token[host_end] not in "@:/":
            host_end += 1
        if host_end == host_start:
            continue
        if host_end < len(token) and token[host_end] not in ":/":
            continue
        userinfo = token[:at_index]
        if host_end == len(token) and "/" in userinfo:
            continue
        if "@" not in userinfo and ":" not in userinfo:
            continue
        leading, separator, _rest = userinfo.partition("@")
        if separator and ":" not in leading:
            return f"{leading}@[REDACTED]@{token[host_start:]}"
        return f"[REDACTED]@{token[host_start:]}"
    return token


def _redact_url_userinfo(text: str) -> str:
    """Redact userinfo from absolute and protocol-relative URLs.

    The scan is a single left-to-right pass. For each URL marker the userinfo
    window ends at whitespace or ``/``; the rightmost ``@`` in that window is
    the userinfo separator, matching URL parsing rules. No regex is used, so
    unterminated userinfo cannot cause backtracking.
    """
    pieces = []
    cursor = 0
    index = 0
    length = len(text)
    while index < length:
        if text.startswith("://", index):
            marker_end = index + 3
        elif text.startswith("//", index) and (
            index == 0 or text[index - 1] != ":"
        ):
            marker_end = index + 2
        else:
            index += 1
            continue

        end = marker_end
        while end < length and not text[end].isspace() and text[end] != "/":
            end += 1
        at_index = text.rfind("@", marker_end, end)
        pieces.append(text[cursor:marker_end])
        if at_index > marker_end:
            pieces.append("[REDACTED]@" + text[at_index + 1:end])
        else:
            pieces.append(text[marker_end:end])
        cursor = end
        index = end
    pieces.append(text[cursor:])
    return "".join(pieces)


def _redact_scp_tokens(text: str) -> str:
    parts = re.split(r"(\s+)", text)
    return "".join(
        part if not part or part.isspace() else _redact_scp_token(part)
        for part in parts
    )


def scrub_text(text: Any, limit: int = 300) -> str:
    scrubbed = str(text)[:_MAX_SCRUB_CHARS]
    scrubbed = _redact_url_userinfo(scrubbed)
    scrubbed = _redact_scp_tokens(scrubbed)
    scrubbed = SENSITIVE_QUERY_PARAM_RE.sub(r"\1[REDACTED]", scrubbed)
    scrubbed = _AUTH_BASIC_RE.sub(r"\1[REDACTED]", scrubbed)
    scrubbed = _SECRET_RE.sub("[REDACTED]", scrubbed)
    return scrubbed[:limit]
