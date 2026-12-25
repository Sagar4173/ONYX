"""Helpers for turning scanner subprocess output into actionable diagnostics.

Scanner stderr frequently starts with deprecation warnings or informational
banners while the useful failure message is at the end. Truncating the raw
output from the start hides the actual cause. These helpers strip known warning
and banner noise, scrub credentials, and keep the meaningful tail.
"""
from __future__ import annotations

import re
from typing import Any, List

from onyx_cli.scrub import scrub_text

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_PYTHON_WARNING_RE = re.compile(
    r"^(?:.*?:\d+:\s+)?[A-Za-z_][\w.]*Warning:\s+.*$"
)
_WARNING_CONTINUATION_RE = re.compile(
    r"^It will be compatible before version\b.*$"
)
_SAFETY_DEPRECATION_PATTERNS = (
    re.compile(r"^\+[=+=]{10,}\+?$"),
    re.compile(r"^.*DEPRECATED: this command \(`check`\) has been DEPRECATED.*$"),
    re.compile(
        r"^We highly encourage switching to the new `scan` command.*$"
    ),
)

_DIAGNOSTIC_WINDOW_CHARS = 4000
_ACTIONABLE_HINT_RE = re.compile(
    r"(?i)\b(?:error|exception|failed|failure|fatal|traceback|"
    r"out of memory|outofmemory|unable|cannot|denied|timed out|timeout|"
    r"invalid|crash|crashed|abort|aborted|killed|no space left)\b"
)


def _strip_ansi(text: str) -> str:
    return _ANSI_ESCAPE_RE.sub("", text)


def _is_noise_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    return any(pattern.match(stripped) for pattern in _SAFETY_DEPRECATION_PATTERNS)


def _filter_output_lines(lines: List[str]) -> List[str]:
    """Drop Python warning blocks and known deprecation banners."""
    filtered: List[str] = []
    in_python_warning = False
    for raw_line in lines:
        line = raw_line.rstrip()
        if _PYTHON_WARNING_RE.match(line):
            in_python_warning = True
            continue
        if in_python_warning:
            stripped = line.strip()
            if not stripped:
                in_python_warning = False
                continue
            if line[:1].isspace():
                # Source line that terminates a Python warning block.
                in_python_warning = False
                continue
            if _WARNING_CONTINUATION_RE.match(stripped):
                continue
            # A non-indented non-warning line ends the warning block and is
            # real output (for example a Safety exception message).
            in_python_warning = False
        if _is_noise_line(line):
            continue
        filtered.append(line)

    while filtered and not filtered[0].strip():
        filtered.pop(0)
    while filtered and not filtered[-1].strip():
        filtered.pop()
    return filtered


def meaningful_output(text: Any, *, limit: int = 240) -> str:
    """Return scrubbed, tail-preserving output with warning noise removed."""
    if text is None:
        return ""
    raw = _strip_ansi(str(text))
    if not raw.strip():
        return ""
    lines = _filter_output_lines(raw.splitlines())
    cleaned = "\n".join(lines).strip()
    if not cleaned:
        return ""
    window = cleaned[-_DIAGNOSTIC_WINDOW_CHARS:]
    scrubbed = scrub_text(window, limit=_DIAGNOSTIC_WINDOW_CHARS).strip()
    if len(scrubbed) > limit:
        scrubbed = scrubbed[-limit:].lstrip()
    return scrubbed


def extract_failure_detail(
    stderr: Any,
    stdout: Any = None,
    *,
    limit: int = 240,
) -> str:
    """Prefer actionable output, falling back to the other stream/any detail.

    Some tools emit a non-fatal warning on stderr while the terminal error is
    on stdout. When both streams contain meaningful text, prefer the stream
    whose tail looks like an error; otherwise keep the conventional stderr
    preference.
    """
    stderr_detail = meaningful_output(stderr, limit=limit)
    stdout_detail = meaningful_output(stdout, limit=limit)
    if stderr_detail and stdout_detail:
        stderr_actionable = bool(_ACTIONABLE_HINT_RE.search(stderr_detail))
        stdout_actionable = bool(_ACTIONABLE_HINT_RE.search(stdout_detail))
        if stdout_actionable and not stderr_actionable:
            return stdout_detail
        return stderr_detail
    return stderr_detail or stdout_detail
