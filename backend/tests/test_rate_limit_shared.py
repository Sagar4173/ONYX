"""Rate-limiter storage selection and shared-counter tests."""
import os
import uuid

import pytest
from limits import parse
from limits.storage import MemoryStorage, RedisStorage, storage_from_string
from limits.strategies import MovingWindowRateLimiter
from starlette.requests import Request

from config import settings
from utils.rate_limit import _client_ip_key, build_limiter


class TestLimiterConfiguration:
    def test_default_limiter_uses_memory(self):
        limiter = build_limiter(None)
        assert isinstance(limiter._storage, MemoryStorage)
        assert limiter._storage_uri is None

    def test_redis_limiter_uses_shared_storage(self):
        limiter = build_limiter("redis://localhost:6379/0")

        assert isinstance(limiter._storage, RedisStorage)
        assert limiter._storage_uri == "redis://localhost:6379/0"
        assert limiter._in_memory_fallback_enabled is True
        assert limiter._key_prefix == settings.redis_key_prefix

    def test_invalid_redis_url_falls_back_to_memory(self):
        limiter = build_limiter("not-a-valid-uri")

        assert isinstance(limiter._storage, MemoryStorage)
        assert limiter._storage_uri is None


def _request_with_forwarded_for(value: str) -> Request:
    return Request(
        {
            "type": "http",
            "headers": [(b"x-forwarded-for", value.encode("ascii"))],
            "client": ("10.0.0.5", 12345),
        }
    )


class TestClientIpKey:
    def test_ignores_forwarded_for_without_trusted_proxy(self, monkeypatch):
        monkeypatch.setattr(settings, "trust_proxy_headers", False)
        request = _request_with_forwarded_for("1.2.3.4")
        assert _client_ip_key(request) == "10.0.0.5"

    def test_uses_last_forwarded_entry_with_trusted_proxy(self, monkeypatch):
        monkeypatch.setattr(settings, "trust_proxy_headers", True)
        request = _request_with_forwarded_for("1.2.3.4, 203.0.113.10")
        assert _client_ip_key(request) == "203.0.113.10"


class TestSharedCounters:
    def test_counters_are_shared_across_storages(self):
        url = os.getenv("REDIS_TEST_URL")
        if not url:
            pytest.skip("Set REDIS_TEST_URL to run the Redis integration test")

        first_storage = storage_from_string(url)
        second_storage = storage_from_string(url)
        if not first_storage.check():
            pytest.skip("REDIS_TEST_URL is not reachable")

        first = MovingWindowRateLimiter(first_storage)
        second = MovingWindowRateLimiter(second_storage)
        limit = parse("2/minute")
        identifier = f"shared-{uuid.uuid4().hex}"

        try:
            assert first.hit(limit, identifier) is True
            assert second.hit(limit, identifier) is True
            assert first.hit(limit, identifier) is False
        finally:
            first_storage.reset()
