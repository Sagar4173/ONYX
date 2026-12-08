"""Shared Redis state and lease tests."""
import os
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import fakeredis
import pytest
from fakeredis import FakeAsyncRedis

from config import settings
from services.infrastructure import shared_state
from services.infrastructure.shared_state import (
    close_redis,
    get_redis,
    shared_key,
    shared_state_status,
)
from utils.redis_lock import acquire_lease, release_lease


@pytest.fixture
async def fake_redis():
    server = fakeredis.FakeServer()
    client = FakeAsyncRedis(server=server, decode_responses=True)
    yield client
    await client.aclose()


class TestSharedState:
    async def test_disabled_without_url(self):
        assert await get_redis() is None
        assert await shared_state_status() == "disabled"

    async def test_connected_client_is_cached(self, monkeypatch):
        monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/0")
        client = MagicMock()
        client.ping = AsyncMock()

        with patch.object(shared_state.redis, "from_url", return_value=client) as from_url:
            assert await get_redis() is client
            assert await get_redis() is client

        from_url.assert_called_once()
        assert await shared_state_status() == "connected"

    async def test_unavailable_client_falls_back(self, monkeypatch):
        monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/0")
        client = MagicMock()
        client.ping = AsyncMock(side_effect=ConnectionError("no redis"))
        client.aclose = AsyncMock()

        with patch.object(
            shared_state.redis, "from_url", return_value=client
        ) as from_url:
            assert await get_redis() is None
            assert await shared_state_status() == "unavailable"

        from_url.assert_called_once()
        client.aclose.assert_awaited_once()

    async def test_close_redis_resets_client(self, monkeypatch):
        monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/0")
        client = MagicMock()
        client.ping = AsyncMock()
        client.aclose = AsyncMock()

        with patch.object(shared_state.redis, "from_url", return_value=client):
            assert await get_redis() is client

        await close_redis()

        client.aclose.assert_awaited_once()
        with patch.object(
            shared_state.redis, "from_url", side_effect=ConnectionError("closed")
        ):
            assert await get_redis() is None

    def test_shared_key_is_namespaced(self, monkeypatch):
        monkeypatch.setattr(settings, "redis_key_prefix", "test-prefix")
        assert shared_key("ws") == "test-prefix:ws"
        assert shared_key("schedule", "abc") == "test-prefix:schedule:abc"


class TestRedisLease:
    async def test_only_one_holder(self, fake_redis):
        first = await acquire_lease(fake_redis, "lease:test", 60)
        second = await acquire_lease(fake_redis, "lease:test", 60)

        assert first is not None
        assert second is None

    async def test_release_requires_matching_token(self, fake_redis):
        token = await acquire_lease(fake_redis, "lease:test", 60)
        assert token is not None

        await release_lease(fake_redis, "lease:test", "wrong-token")
        assert await fake_redis.get("lease:test") == token

        await release_lease(fake_redis, "lease:test", token)
        assert await fake_redis.get("lease:test") is None

    async def test_expired_lease_can_be_reacquired(self, fake_redis):
        first = await acquire_lease(fake_redis, "lease:test", 1)
        assert first is not None

        # Simulate expiry without waiting a full second.
        await fake_redis.delete("lease:test")

        second = await acquire_lease(fake_redis, "lease:test", 60)
        assert second is not None
        assert second != first


class TestRealRedisLease:
    async def test_lease_round_trip(self):
        url = os.getenv("REDIS_TEST_URL")
        if not url:
            pytest.skip("Set REDIS_TEST_URL to run the Redis integration test")

        import redis.asyncio as aioredis

        client = aioredis.from_url(url, decode_responses=True)
        try:
            await client.ping()
        except Exception:
            await client.aclose()
            pytest.skip("REDIS_TEST_URL is not reachable")

        key = f"{settings.redis_key_prefix}:test:{uuid.uuid4().hex}"
        try:
            token = await acquire_lease(client, key, 30)
            assert token is not None
            assert await acquire_lease(client, key, 30) is None

            await release_lease(client, key, token)
            assert await client.get(key) is None
        finally:
            await client.delete(key)
            await client.aclose()
