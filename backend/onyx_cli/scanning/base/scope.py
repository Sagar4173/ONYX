"""Shared target-scope validation for DAST scanners."""
from __future__ import annotations

from typing import Iterable
from urllib.parse import urlparse


def _normalize_host(host: str) -> str:
    return host.strip().lower().rstrip(".")


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)


def is_target_allowed(target_url: str, allowlist: Iterable[str] | None) -> bool:
    """Return True when ``target_url`` is an http(s) URL inside ``allowlist``.

    Allowlist entries may be bare hosts (``example.com``), wildcard hosts
    (``*.example.com``), host/port pairs, or full scheme URLs including a
    scheme and optional port. Bare hosts allow subdomains but never a
    different registrable domain or an explicit non-default port.
    """
    if not allowlist or not isinstance(target_url, str):
        return False
    if (
        not target_url
        or any(ch.isspace() for ch in target_url)
        or _has_control_chars(target_url)
    ):
        return False

    parsed = urlparse(target_url)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return False
    if not parsed.hostname:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    try:
        explicit_target_port = parsed.port
    except ValueError:
        return False
    default_port = 443 if scheme == "https" else 80
    target_port = explicit_target_port or default_port
    target_host = _normalize_host(parsed.hostname)

    for raw_entry in allowlist:
        raw_text = str(raw_entry)
        if _has_control_chars(raw_text):
            continue
        entry = raw_text.strip().lower()
        if not entry:
            continue

        allowed_scheme = None
        allowed_explicit_port = None
        if "://" in entry:
            allowed = urlparse(entry)
            allowed_scheme = allowed.scheme.lower()
            if allowed_scheme not in ("http", "https"):
                continue
            if allowed_scheme != scheme:
                continue
            allowed_host = allowed.hostname
            try:
                allowed_explicit_port = allowed.port
            except ValueError:
                continue
            if allowed_explicit_port is not None and target_port != allowed_explicit_port:
                continue
            if allowed_explicit_port is None and target_port != default_port:
                continue
        else:
            host_entry = entry.split("/", 1)[0]
            parsed_entry = urlparse("//" + host_entry)
            allowed_host = parsed_entry.hostname
            try:
                allowed_explicit_port = parsed_entry.port
            except ValueError:
                continue
            if allowed_explicit_port is not None and target_port != allowed_explicit_port:
                continue
            if (
                allowed_explicit_port is None
                and explicit_target_port is not None
                and explicit_target_port != default_port
            ):
                continue

        if not allowed_host:
            continue
        allowed_host = _normalize_host(allowed_host)
        if allowed_host.startswith("*."):
            base = allowed_host[2:]
            if base and target_host.endswith("." + base):
                return True
            continue
        if target_host == allowed_host or target_host.endswith("." + allowed_host):
            return True

    return False
