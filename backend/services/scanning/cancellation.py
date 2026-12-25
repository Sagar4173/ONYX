"""Cross-worker scan cancellation flags backed by Redis.

Cancellation is best-effort. Without Redis the process-local ``active_scans``
map remains authoritative, so only the worker that handled the stop request
observes the flag.
"""
import logging

from config import settings
from services.infrastructure.shared_state import get_redis, shared_key
from utils.log_sanitization import sanitize_log_value

logger = logging.getLogger(__name__)


def _key(scan_id: str) -> str:
    return shared_key("scan", "cancelled", scan_id)


async def mark_scan_cancelled(scan_id: str) -> None:
    """Publish a cancellation flag that every worker can observe."""
    client = await get_redis()
    if client is None:
        return
    try:
        await client.set(
            _key(scan_id),
            "1",
            ex=max(1, int(settings.scan_cancel_ttl_seconds)),
        )
    except Exception as exc:
        logger.warning(
            "Shared state: failed to mark scan %s cancelled (%s)",
            sanitize_log_value(scan_id),
            type(exc).__name__,
        )


async def is_scan_cancelled(scan_id: str, local: bool = False) -> bool:
    """Return True when the scan was cancelled locally or by another worker."""
    if local:
        return True

    client = await get_redis()
    if client is None:
        return False
    try:
        return bool(await client.exists(_key(scan_id)))
    except Exception as exc:
        logger.warning(
            "Shared state: failed to read cancellation for scan %s (%s)",
            sanitize_log_value(scan_id),
            type(exc).__name__,
        )
        return False


async def clear_scan_cancelled(scan_id: str) -> None:
    """Remove the shared flag after the runner exits."""
    client = await get_redis()
    if client is None:
        return
    try:
        await client.delete(_key(scan_id))
    except Exception as exc:
        logger.warning(
            "Shared state: failed to clear cancellation for scan %s (%s)",
            scan_id,
            type(exc).__name__,
        )
