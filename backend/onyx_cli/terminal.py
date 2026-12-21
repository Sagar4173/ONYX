"""Small, dependency-free terminal formatting helpers."""
from __future__ import annotations

import os
import re
import shutil
import sys
import textwrap
import unicodedata
from typing import TextIO

_ANSI_SEQUENCE = re.compile(
    r"(?:\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-_])"
)

_ANSI = {
    "bold": "1",
    "green": "32",
    "red": "31",
    "yellow": "33",
    "dim": "2",
}


def supports_color(stream: TextIO | None = None, *, no_color: bool = False) -> bool:
    """Enable ANSI color only for an interactive terminal that allows it."""
    if no_color or "NO_COLOR" in os.environ:
        return False
    if (os.environ.get("TERM") or "").lower() == "dumb":
        return False
    target = sys.stdout if stream is None else stream
    return bool(getattr(target, "isatty", lambda: False)())


def style(text: str, style_name: str, *, color: bool) -> str:
    if not color or style_name not in _ANSI:
        return text
    return f"\x1b[{_ANSI[style_name]}m{text}\x1b[0m"


def terminal_width(stream: TextIO | None = None, default: int = 80) -> int:
    target = sys.stdout if stream is None else stream
    if not bool(getattr(target, "isatty", lambda: False)()):
        return default
    return max(32, shutil.get_terminal_size(fallback=(default, 24)).columns)


def safe_text(value: object, limit: int = 500) -> str:
    """Make untrusted scanner text safe for a single terminal line."""
    raw = str(value).replace("\r\n", " ").replace("\n", " ").replace("\r", " ").replace("\t", " ")
    raw = _ANSI_SEQUENCE.sub("", raw)
    cleaned = []
    for char in raw:
        category = unicodedata.category(char)
        if category.startswith("C"):
            cleaned.append("?")
        else:
            cleaned.append(char)
    text = " ".join("".join(cleaned).split())
    return text[:limit]


def wrap_line(prefix: str, content: str, width: int = 80) -> list[str]:
    """Wrap a labeled line, keeping continuation text aligned under the content."""
    width = max(20, width)
    if len(prefix) >= width:
        return [prefix[: max(0, width - 3)] + "...", *wrap_line("", content, width)]
    available = width - len(prefix)
    chunks = textwrap.wrap(
        content,
        width=max(1, available),
        break_long_words=True,
        break_on_hyphens=False,
        replace_whitespace=False,
        drop_whitespace=True,
    ) or [""]
    lines = [prefix + chunks[0]]
    indent = " " * len(prefix)
    for chunk in chunks[1:]:
        lines.append(indent + chunk)
    return lines
