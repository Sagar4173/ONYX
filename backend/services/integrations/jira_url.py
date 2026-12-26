"""Normalize and guard user-supplied Jira site URLs.

Jira credentials are sent to the configured site, so the site must be a public
HTTPS endpoint. These helpers reject embedded credentials, non-HTTPS schemes,
path tricks, and private/loopback/link-local resolutions before a request is
made.
"""

import ipaddress
import re
import socket
from typing import Callable, List, Optional, Tuple
from urllib.parse import urlsplit, urlunsplit


class JiraUrlError(ValueError):
    """Raised when a Jira site URL is malformed or unsafe."""


_PATH_SEGMENT = re.compile(r"^[A-Za-z0-9._~-]+$")
_HOST_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_MAX_HOST_LENGTH = 253
_BLOCKED_SUFFIXES = (
    ".local",
    ".internal",
    ".localhost",
    ".home.arpa",
)
_GLOBAL_CHECK_ERROR = "Jira site URL must resolve to a public address"
_BLOCKED_IPV6_NETWORKS = (
    # Deprecated IPv4-compatible addresses (includes ::/128 and ::1/128).
    ipaddress.ip_network("::/96"),
    # IETF protocol assignments, including ORCHIDv2 (2001:20::/28), Drone
    # RID (2001:30::/28), AMT, and benchmarking space. Python reports some of
    # these as global even though they are not globally routable.
    ipaddress.ip_network("2001::/23"),
    # RFC 8215 local-use NAT64 prefix: never a public destination.
    ipaddress.ip_network("64:ff9b:1::/48"),
)
_NAT64_PREFIXES = (
    # RFC 6052 well-known prefix; the IPv4 address is in the last 32 bits.
    ipaddress.ip_network("64:ff9b::/96"),
)


Resolver = Callable[..., List[Tuple]]


def _reject_invalid_host(host: str) -> None:
    if not host:
        raise JiraUrlError("Jira site URL must include a hostname")
    if len(host) > _MAX_HOST_LENGTH:
        raise JiraUrlError("Jira site URL has an invalid hostname")
    if host == "localhost" or any(host.endswith(suffix) for suffix in _BLOCKED_SUFFIXES):
        raise JiraUrlError("Jira site URL must use a public hostname")

    try:
        ipaddress.ip_address(host)
    except ValueError:
        # Malformed or unavailable input; ignore this recoverable error and continue.
        pass
    else:
        # IP literals are allowed only when the resolution guard accepts them.
        return

    labels = host.split(".")
    if len(labels) < 2 or any(
        not _HOST_LABEL.match(label) for label in labels
    ):
        raise JiraUrlError(
            "Jira site URL must use a valid fully qualified hostname"
        )


def normalize_jira_site(raw: str) -> str:
    """Return a canonical ``https://host[:port][/context]`` URL."""
    if not isinstance(raw, str):
        raise JiraUrlError("Jira site URL must be a string")

    text = raw.strip()
    if not text:
        raise JiraUrlError("Jira site URL is required")
    if any(ord(character) < 0x20 or ord(character) == 0x7F for character in text):
        raise JiraUrlError("Jira site URL contains control characters")
    if "\\" in text:
        raise JiraUrlError("Jira site URL contains an invalid character")

    try:
        split = urlsplit(text)
    except ValueError:
        raise JiraUrlError("Jira site URL is malformed")
    if split.scheme.lower() != "https":
        raise JiraUrlError("Jira site URL must use HTTPS")
    if "@" in split.netloc or split.username or split.password:
        raise JiraUrlError("Jira site URL must not contain credentials")
    if split.query or split.fragment:
        raise JiraUrlError("Jira site URL must not contain a query or fragment")

    hostname = split.hostname
    if not hostname:
        raise JiraUrlError("Jira site URL must include a hostname")

    try:
        host = hostname.encode("idna").decode("ascii").strip(".").lower()
    except UnicodeError:
        raise JiraUrlError("Jira site URL has an invalid hostname")
    _reject_invalid_host(host)

    try:
        port = split.port
    except ValueError:
        raise JiraUrlError("Jira site URL has an invalid port")
    if port is not None and not (1 <= port <= 65535):
        raise JiraUrlError("Jira site URL has an invalid port")

    netloc = f"[{host}]" if ":" in host else host
    if port is not None:
        netloc = f"{netloc}:{port}"

    path = split.path.rstrip("/")
    if path:
        segments = path.split("/")[1:]
        if any(
            segment in {"", ".", ".."} or not _PATH_SEGMENT.match(segment)
            for segment in segments
        ):
            raise JiraUrlError("Jira site URL has an invalid path")

    return urlunsplit(("https", netloc, path, "", ""))


def _resolve_addresses(host: str, port: int, resolver: Resolver) -> List[str]:
    try:
        results = resolver(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, OSError) as exc:
        # Deliberately generic: callers cannot distinguish NXDOMAIN from a
        # private-address rejection, which removes an internal DNS oracle.
        raise JiraUrlError(_GLOBAL_CHECK_ERROR) from exc

    addresses: List[str] = []
    for result in results or []:
        sockaddr = result[4]
        if not sockaddr:
            continue
        address = str(sockaddr[0]).split("%", 1)[0]
        if address and address not in addresses:
            addresses.append(address)

    if not addresses:
        raise JiraUrlError(_GLOBAL_CHECK_ERROR)
    return addresses


def _is_public_address(address: str) -> bool:
    """Return True only for globally routable unicast addresses.

    ``ipaddress.is_global`` alone accepts IPv6 forms that embed a private IPv4
    address (NAT64, IPv4-mapped, 6to4) and some deprecated site-local ranges.
    Embedded IPv4 addresses are unpacked and validated recursively.
    """
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return False

    if isinstance(parsed, ipaddress.IPv4Address):
        return bool(parsed.is_global) and not (
            parsed.is_private
            or parsed.is_loopback
            or parsed.is_link_local
            or parsed.is_multicast
            or parsed.is_reserved
            or parsed.is_unspecified
        )

    if (
        parsed.is_loopback
        or parsed.is_link_local
        or parsed.is_multicast
        or parsed.is_unspecified
        or parsed.is_site_local
    ):
        return False

    for network in _BLOCKED_IPV6_NETWORKS:
        if parsed in network:
            return False

    if parsed.ipv4_mapped is not None:
        return _is_public_address(str(parsed.ipv4_mapped))

    if parsed.sixtofour is not None or parsed.teredo:
        return False

    for prefix in _NAT64_PREFIXES:
        if parsed in prefix:
            embedded = ipaddress.IPv4Address(int(parsed) & 0xFFFFFFFF)
            return _is_public_address(str(embedded))

    if parsed.is_private or parsed.is_reserved:
        return False

    return bool(parsed.is_global)


def resolve_public_addresses(
    host: str,
    port: int,
    resolver: Optional[Resolver] = None,
) -> List[str]:
    """Resolve a host and return every address after validating all of them."""
    active_resolver = resolver or socket.getaddrinfo
    addresses = _resolve_addresses(host, port, active_resolver)
    for address in addresses:
        if not _is_public_address(address):
            raise JiraUrlError(_GLOBAL_CHECK_ERROR)
    return addresses


def resolve_public_address(
    host: str,
    port: int,
    resolver: Optional[Resolver] = None,
) -> str:
    """Resolve a host and return the first validated public address."""
    return resolve_public_addresses(host, port, resolver)[0]


def resolve_public_jira_host(
    site_url: str,
    resolver: Optional[Resolver] = None,
) -> str:
    """Return a validated public IP for a normalized Jira site URL."""
    normalized = normalize_jira_site(site_url)
    split = urlsplit(normalized)
    return resolve_public_address(
        split.hostname or "",
        split.port or 443,
        resolver,
    )


def ensure_public_jira_host(
    site_url: str,
    resolver: Optional[Resolver] = None,
) -> None:
    """Reject a site that resolves to any non-global address.

    The resolver runs immediately before each outbound request. Callers that
    make a real network request should use ``resolve_public_jira_host`` and pin
    the returned address so a second DNS lookup cannot change the destination.
    Redirects are disabled by the client so a public endpoint cannot bounce the
    request to a private address.
    """
    resolve_public_jira_host(site_url, resolver=resolver)
