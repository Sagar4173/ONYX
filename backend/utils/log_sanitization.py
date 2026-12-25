"""Sanitize untrusted values before writing them to log lines."""
from typing import Any

_MAX_LOG_VALUE_CHARS = 500


def sanitize_log_value(value: Any, limit: int = _MAX_LOG_VALUE_CHARS) -> str:
    """Collapse line breaks and bound a value so it stays on one log line."""
    text = str(value)
    # CodeQL's log-injection query recognizes replace() with these literals as
    # the sanitizer flow; keep them explicit in this order.
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    if limit > 0 and len(text) > limit:
        return text[:limit]
    return text
