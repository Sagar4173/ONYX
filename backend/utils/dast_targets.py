"""Validation for project-scan DAST targets."""
from ipaddress import ip_address
from typing import List
from urllib.parse import urlparse

from onyx_cli.scanning.base.scope import is_target_allowed

_BLOCKED_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".home.arpa",
    ".lan",
    ".home",
    ".corp",
    ".intranet",
)

_TARGET_ERROR = (
    "Enter a valid public http:// or https:// target URL without credentials."
)

_AUTHORIZATION_ERROR = (
    "DAST target authorization is required: confirm you own the target or "
    "have explicit permission to test it."
)


def require_dast_authorization(authorized: object) -> None:
    """Require an explicit ownership/authorization attestation before DAST."""
    if authorized is not True:
        raise ValueError(_AUTHORIZATION_ERROR)


def validate_authorized_dast_target(value: object, authorized: object) -> str:
    """Validate both an explicit attestation and the target URL itself."""
    require_dast_authorization(authorized)
    return normalize_dast_target_url(value)


def configured_allowlist() -> List[str]:
    from config import settings

    raw = getattr(settings, "dast_target_allowlist", "") or ""
    if isinstance(raw, (list, tuple)):
        return [str(item).strip() for item in raw if str(item).strip()]
    return [part.strip() for part in str(raw).split(",") if part.strip()]


def normalize_dast_target_url(value: object) -> str:
    """Validate a DAST target URL and return its trimmed form.

    When ``DAST_TARGET_ALLOWLIST`` is configured, targets must match it. Without
    a server allowlist, explicit public http(s) targets are accepted while
    loopback, private, link-local, and internal hostnames are rejected to avoid
    server-side request forgery against the deployment network.
    """
    raw = str(value or "").strip()
    if not raw:
        raise ValueError(_TARGET_ERROR)
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        raise ValueError(_TARGET_ERROR)
    parsed = urlparse(raw)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError(_TARGET_ERROR)
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("DAST target URL must not embed credentials.")
    try:
        parsed.port
    except ValueError:
        raise ValueError(_TARGET_ERROR) from None

    host = parsed.hostname.lower().rstrip(".")
    allowlist = configured_allowlist()
    if allowlist:
        if not is_target_allowed(raw, allowlist):
            raise ValueError(
                "DAST target URL host is not in the server allowlist."
            )
        return raw

    if (
        not host
        or "%" in host
        or host == "localhost"
        or host.endswith(_BLOCKED_HOST_SUFFIXES)
    ):
        raise ValueError(
            "DAST target URL must be a public http(s) address; private or "
            "internal hosts require a server allowlist entry."
        )
    try:
        ip = ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    ):
        raise ValueError(
            "DAST target URL must be a public http(s) address; private or "
            "internal hosts require a server allowlist entry."
        )
    if ip is None:
        labels = host.split(".")
        numeric_labels = all(
            label.isdigit()
            or (
                label.startswith("0x")
                and len(label) > 2
                and all(ch in "0123456789abcdef" for ch in label[2:])
            )
            for label in labels
        )
        # Require a normal multi-label DNS name. This blocks single-label
        # internal service names and shorthand numeric hosts such as "127.1"
        # or "2130706433" that some HTTP clients resolve to loopback.
        if (
            len(labels) < 2
            or any(not label for label in labels)
            or numeric_labels
            or not any(ch.isalpha() for ch in host)
        ):
            raise ValueError(
                "DAST target URL must be a public http(s) address; private or "
                "internal hosts require a server allowlist entry."
            )
    return raw
