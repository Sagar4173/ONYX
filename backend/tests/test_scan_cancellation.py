from unittest.mock import AsyncMock, patch

import pytest

from config import settings
from services.scanning import cancellation


def _redis(exists=0):
    client = AsyncMock()
    client.set = AsyncMock(return_value=True)
    client.exists = AsyncMock(return_value=exists)
    client.delete = AsyncMock(return_value=1)
    return client


@pytest.mark.asyncio
async def test_mark_scan_cancelled_sets_ttl(monkeypatch):
    monkeypatch.setattr(settings, "scan_cancel_ttl_seconds", 120)
    client = _redis()
    with patch.object(cancellation, "get_redis", AsyncMock(return_value=client)):
        await cancellation.mark_scan_cancelled("scan-1")

    client.set.assert_awaited_once_with(
        "onyx:scan:cancelled:scan-1", "1", ex=120
    )


@pytest.mark.asyncio
async def test_is_scan_cancelled_reads_shared_flag():
    client = _redis(exists=1)
    with patch.object(cancellation, "get_redis", AsyncMock(return_value=client)):
        assert await cancellation.is_scan_cancelled("scan-1") is True

    client = _redis(exists=0)
    with patch.object(cancellation, "get_redis", AsyncMock(return_value=client)):
        assert await cancellation.is_scan_cancelled("scan-1") is False


@pytest.mark.asyncio
async def test_local_cancellation_short_circuits_without_redis():
    get_redis = AsyncMock(return_value=_redis())
    with patch.object(cancellation, "get_redis", get_redis):
        assert await cancellation.is_scan_cancelled("scan-1", local=True) is True

    get_redis.assert_not_awaited()


@pytest.mark.asyncio
async def test_is_scan_cancelled_without_redis_is_false():
    with patch.object(cancellation, "get_redis", AsyncMock(return_value=None)):
        assert await cancellation.is_scan_cancelled("scan-1") is False


@pytest.mark.asyncio
async def test_clear_scan_cancelled_deletes_key():
    client = _redis()
    with patch.object(cancellation, "get_redis", AsyncMock(return_value=client)):
        await cancellation.clear_scan_cancelled("scan-1")

    client.delete.assert_awaited_once_with("onyx:scan:cancelled:scan-1")


@pytest.mark.asyncio
async def test_redis_failures_are_best_effort(caplog):
    client = _redis()
    client.set.side_effect = RuntimeError("down")
    client.exists.side_effect = RuntimeError("down")
    client.delete.side_effect = RuntimeError("down")
    with patch.object(cancellation, "get_redis", AsyncMock(return_value=client)):
        await cancellation.mark_scan_cancelled("scan-1")
        assert await cancellation.is_scan_cancelled("scan-1") is False
        await cancellation.clear_scan_cancelled("scan-1")

    assert "down" not in caplog.text
