"""Atomic Redis leases used to coordinate work across backend workers."""
import logging
import uuid
from typing import Optional

from redis.asyncio import Redis

logger = logging.getLogger(__name__)

# Only delete the key when the caller still owns it. This prevents a worker
# whose lease expired from deleting a newer worker's lock.
_RELEASE_SCRIPT = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""


async def acquire_lease(
    client: Redis, key: str, ttl_seconds: int
) -> Optional[str]:
    """
    Acquire ``key`` for ``ttl_seconds``.

    Returns an ownership token on success, or None when another worker holds
    the lease.
    """
    token = uuid.uuid4().hex
    acquired = await client.set(
        key,
        token,
        nx=True,
        px=max(1, int(ttl_seconds * 1000)),
    )
    return token if acquired else None


async def release_lease(client: Redis, key: str, token: str) -> None:
    """Release ``key`` only if it is still owned by ``token``."""
    try:
        await client.eval(_RELEASE_SCRIPT, 1, key, token)
    except Exception as exc:
        # A failed release only delays the next run until the TTL expires.
        logger.warning(
            "Shared state: failed to release lease %s (%s)",
            key,
            type(exc).__name__,
        )
