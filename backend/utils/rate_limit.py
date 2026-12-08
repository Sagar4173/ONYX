"""
Shared SlowAPI rate limiter instance.

Defined in its own module so routes can import it without circular imports.
"""
import logging
from typing import Optional

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from config import settings

logger = logging.getLogger(__name__)


def _client_ip_key(request: Request) -> str:
    """
    Key rate limits by client IP, honoring the proxy-set X-Forwarded-For header.

    Uses the LAST entry: proxies append the real client IP after any
    client-supplied values, so `X-Forwarded-For: 1.2.3.4` from an attacker
    cannot spoof the limit key when a trusted proxy (nginx with
    `proxy_set_header X-Forwarded-For $remote_addr`) is in front.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        client_ip = forwarded.split(",")[-1].strip()
        if client_ip:
            return client_ip
    return get_remote_address(request)


class _FastAPILimiter(Limiter):
    """
    Limiter tuned for FastAPI's dict-returning endpoints.

    With headers_enabled=True, slowapi's per-response injection calls
    _inject_headers(kwargs.get("response"), ...) after the endpoint runs.
    FastAPI only injects a `response: Response` kwarg when the endpoint
    signature declares one, so plain dict returns would raise
    "parameter `response` must be an instance of starlette.responses.Response".
    Skip injection when there is no Response object; the 429 handler and
    Response-returning endpoints (e.g. streaming chat) still get headers.
    """

    def _inject_headers(self, response, current_limit):
        if response is None:
            return response
        return super()._inject_headers(response, current_limit)


def build_limiter(redis_url: Optional[str]) -> Limiter:
    """
    Build a limiter with Redis storage when configured.

    SlowAPI keeps per-process memory storage by default. Redis makes counters
    shared across workers; the in-memory fallback keeps the API usable during
    a Redis outage.
    """
    kwargs = {
        "key_func": _client_ip_key,
        "headers_enabled": True,
    }
    if redis_url:
        try:
            return _FastAPILimiter(
                storage_uri=redis_url,
                key_prefix=settings.redis_key_prefix,
                in_memory_fallback_enabled=True,
                **kwargs,
            )
        except Exception as exc:
            # A malformed URL or unsupported scheme should not prevent startup.
            # Health reports shared state as unavailable when configured.
            logger.warning(
                "Shared rate-limit storage unavailable (%s); using in-process storage",
                type(exc).__name__,
            )
    return _FastAPILimiter(**kwargs)


limiter = build_limiter(settings.redis_url)
