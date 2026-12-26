"""
Optional Redis-backed shared state for multi-worker deployments.

When ``REDIS_URL`` is unset the application keeps its original in-process
behavior. When it is set, this module owns the single async Redis client used
by rate limiting, WebSocket fan-out, and scheduler leases.
"""
import logging
import time
from typing import Any, Dict, Optional

import redis.asyncio as redis
from redis.asyncio import Redis

from config import settings

logger = logging.getLogger(__name__)

# Retry a failed connection at most once per interval so a Redis outage does
# not add a connection attempt to every request or notification.
_RETRY_SECONDS = 30.0

_STATE: Dict[str, Any] = {
    "client": None,
    "initialized": False,
    "next_retry_at": 0.0,
}


def redis_enabled() -> bool:
    """Return True when shared state is configured."""
    return bool(settings.redis_url)


def shared_key(*parts: str) -> str:
    """Build a namespaced Redis key."""
    return ":".join((settings.redis_key_prefix, *parts))


async def get_redis() -> Optional[Redis]:
    """
    Return the shared Redis client, or None when disabled/unavailable.

    A failed connection is cached briefly; callers fall back to local behavior
    instead of failing the request or notification.
    """
    if not redis_enabled():
        return None

    existing = _STATE["client"]
    if existing is not None:
        return existing

    now = time.monotonic()
    if _STATE["initialized"] and now < _STATE["next_retry_at"]:
        return None

    _STATE["initialized"] = True
    client: Optional[Redis] = None
    try:
        client = redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
            health_check_interval=30,
        )
        await client.ping()
    except Exception as exc:
        # Never log the URL: it may contain a password.
        logger.warning(
            "Shared state: Redis unavailable (%s); using local fallback",
            type(exc).__name__,
        )
        _STATE["next_retry_at"] = time.monotonic() + _RETRY_SECONDS
        _STATE["client"] = None
        if client is not None:
            try:
                await client.aclose()
            except Exception:
                # Best-effort operation; a recoverable failure must not mask the primary result.
                _ = None
        return None

    _STATE["client"] = client
    _STATE["next_retry_at"] = 0.0
    logger.info("Shared state: Redis connected")
    return client


async def close_redis() -> None:
    """Close the shared client, if any."""
    client = _STATE["client"]
    _STATE["client"] = None
    _STATE["initialized"] = False
    _STATE["next_retry_at"] = 0.0

    if client is not None:
        try:
            await client.aclose()
        except Exception as exc:
            logger.warning(
                "Shared state: error closing Redis client (%s)",
                type(exc).__name__,
            )


async def shared_state_status() -> str:
    """Return ``disabled``, ``connected``, or ``unavailable`` for health."""
    if not redis_enabled():
        return "disabled"

    client = await get_redis()
    if client is None:
        return "unavailable"

    try:
        await client.ping()
        return "connected"
    except Exception:
        return "unavailable"


def reset_shared_state_for_tests() -> None:
    """Reset cached state without awaiting close (test helper only)."""
    _STATE["client"] = None
    _STATE["initialized"] = False
    _STATE["next_retry_at"] = 0.0
