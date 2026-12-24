"""WebSocket manager shared fan-out tests."""
import asyncio
import json
import os
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import fakeredis
import pytest
from fakeredis import FakeAsyncRedis

from services.notifications.websocket_manager import ConnectionManager


class FakeWebSocket:
    def __init__(self):
        self.accepted = False
        self.messages = []
        self.client = SimpleNamespace(host="test-client")

    async def accept(self):
        self.accepted = True

    async def send_json(self, message):
        self.messages.append(message)

    def scan_updates(self):
        return [
            message
            for message in self.messages
            if message.get("type") == "scan_update"
        ]


async def _wait_for(predicate, timeout=3.0):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("condition was not met before timeout")


@pytest.fixture
async def redis_pair():
    server = fakeredis.FakeServer()
    first = FakeAsyncRedis(server=server, decode_responses=True)
    second = FakeAsyncRedis(server=server, decode_responses=True)
    yield first, second
    await first.aclose()
    await second.aclose()


class TestLocalDelivery:
    async def test_targeted_notification_reaches_only_that_user(self):
        manager = ConnectionManager()
        sender = FakeWebSocket()
        other = FakeWebSocket()

        await manager.connect(sender, "user-1")
        await manager.connect(other, "user-2")

        await manager.notify_scan_started("scan-1", "Project", user_id="user-1")

        assert len(sender.scan_updates()) == 1
        assert sender.scan_updates()[0]["data"]["scan_id"] == "scan-1"
        assert other.scan_updates() == []

    async def test_scan_started_defaults_to_nonzero_progress(self):
        manager = ConnectionManager()
        sender = FakeWebSocket()
        await manager.connect(sender, "user-1")

        await manager.notify_scan_started("scan-1", "Project", user_id="user-1")

        data = sender.scan_updates()[0]["data"]
        assert data["status"] == "started"
        assert data["progress"] == 5

    async def test_progress_includes_scan_state(self):
        manager = ConnectionManager()
        sender = FakeWebSocket()
        await manager.connect(sender, "user-1")
        state = {
            "phase": "scanning",
            "progress": 45,
            "scanners": [{"name": "semgrep", "state": "completed"}],
        }

        await manager.notify_scan_progress(
            "scan-1",
            "Project",
            45,
            "Running bandit",
            user_id="user-1",
            scan_state=state,
        )

        data = sender.scan_updates()[0]["data"]
        assert data["status"] == "running"
        assert data["progress"] == 45
        assert data["scan_state"] == state

    async def test_failure_preserves_progress_and_scan_state(self):
        manager = ConnectionManager()
        sender = FakeWebSocket()
        await manager.connect(sender, "user-1")
        state = {"phase": "failed", "progress": 62}

        await manager.notify_scan_failed(
            "scan-1",
            "Project",
            "boom",
            user_id="user-1",
            progress=62,
            scan_state=state,
        )

        data = sender.scan_updates()[0]["data"]
        assert data["status"] == "failed"
        assert data["progress"] == 62
        assert data["error"] == "boom"
        assert data["error_message"] == "boom"
        assert data["scan_state"] == state

    async def test_cancellation_preserves_progress(self):
        manager = ConnectionManager()
        sender = FakeWebSocket()
        await manager.connect(sender, "user-1")
        state = {"phase": "cancelled", "progress": 37}

        await manager.notify_scan_cancelled(
            "scan-1",
            "Project",
            user_id="user-1",
            progress=37,
            scan_state=state,
        )

        data = sender.scan_updates()[0]["data"]
        assert data["status"] == "cancelled"
        assert data["progress"] == 37
        assert data["scan_state"] == state

    async def test_partial_completion_uses_partial_status(self):
        manager = ConnectionManager()
        sender = FakeWebSocket()
        await manager.connect(sender, "user-1")

        await manager.notify_scan_completed(
            "scan-1",
            "Project",
            1,
            {"high": 1},
            user_id="user-1",
            status="partial",
            scan_state={"phase": "partial", "progress": 100},
        )

        data = sender.scan_updates()[0]["data"]
        assert data["status"] == "partial"
        assert data["progress"] == 100
        assert "partially" in data["message"]

    async def test_broadcast_reaches_all_without_user_id(self):
        manager = ConnectionManager()
        first = FakeWebSocket()
        second = FakeWebSocket()

        await manager.connect(first, "user-1")
        await manager.connect(second, "user-2")

        await manager.notify_scan_completed("scan-1", "Project", 3, {"high": 1})

        assert len(first.scan_updates()) == 1
        assert len(second.scan_updates()) == 1


class TestSharedDelivery:
    async def test_notification_crosses_worker_boundaries(self, redis_pair):
        first_redis, second_redis = redis_pair
        first_manager = ConnectionManager(redis_client=first_redis)
        second_manager = ConnectionManager(redis_client=second_redis)

        await first_manager.start()
        await second_manager.start()

        on_first = FakeWebSocket()
        on_second = FakeWebSocket()
        other_user = FakeWebSocket()

        await first_manager.connect(on_first, "user-1")
        await second_manager.connect(on_second, "user-1")
        await second_manager.connect(other_user, "user-2")

        await first_manager.notify_scan_started("scan-1", "Project", user_id="user-1")

        await _wait_for(
            lambda: on_first.scan_updates() and on_second.scan_updates()
        )
        assert len(on_first.scan_updates()) == 1
        assert len(on_second.scan_updates()) == 1
        assert other_user.scan_updates() == []

        await first_manager.stop()
        await second_manager.stop()

    async def test_broadcast_crosses_worker_boundaries(self, redis_pair):
        first_redis, second_redis = redis_pair
        first_manager = ConnectionManager(redis_client=first_redis)
        second_manager = ConnectionManager(redis_client=second_redis)

        await first_manager.start()
        await second_manager.start()

        on_second = FakeWebSocket()
        await second_manager.connect(on_second, "user-2")

        await first_manager.notify_scan_failed("scan-1", "Project", "boom")

        await _wait_for(lambda: on_second.scan_updates())
        update = on_second.scan_updates()[0]["data"]
        assert update["status"] == "failed"
        assert update["error"] == "boom"

        await first_manager.stop()
        await second_manager.stop()

    async def test_publish_failure_falls_back_to_local_delivery(self):
        redis_client = MagicMock()
        redis_client.publish = AsyncMock(side_effect=ConnectionError("gone"))

        manager = ConnectionManager(redis_client=redis_client)
        manager._listener_task = object()
        websocket = FakeWebSocket()
        await manager.connect(websocket, "user-1")

        await manager.notify_login_alert(
            "user-1", "Browser", "Unknown", "127.0.0.1"
        )

        assert len(websocket.messages) == 2
        assert websocket.messages[1]["type"] == "security_alert"

    async def test_malformed_shared_payload_is_ignored(self):
        manager = ConnectionManager()
        websocket = FakeWebSocket()
        await manager.connect(websocket, "user-1")

        await manager._dispatch_payload("not-json")
        await manager._dispatch_payload(json.dumps({"message": "not-a-dict"}))
        await manager._dispatch_payload(
            json.dumps({"user_id": 123, "message": {"type": "scan_update"}})
        )

        assert len(websocket.messages) == 1


class TestRealRedisPubSub:
    async def test_notification_crosses_clients_over_redis(self):
        url = os.getenv("REDIS_TEST_URL")
        if not url:
            pytest.skip("Set REDIS_TEST_URL to run the Redis integration test")

        import redis.asyncio as aioredis

        first_redis = aioredis.from_url(url, decode_responses=True)
        second_redis = aioredis.from_url(url, decode_responses=True)
        try:
            await first_redis.ping()
        except Exception:
            await first_redis.aclose()
            await second_redis.aclose()
            pytest.skip("REDIS_TEST_URL is not reachable")

        # Keep this channel unique so a busy CI Redis cannot inject messages.
        channel = f"onyx:test:ws:{uuid.uuid4().hex}"
        first_manager = ConnectionManager(redis_client=first_redis)
        second_manager = ConnectionManager(redis_client=second_redis)
        first_manager._channel = channel
        second_manager._channel = channel

        try:
            await first_manager.start()
            await second_manager.start()

            on_second = FakeWebSocket()
            other_user = FakeWebSocket()
            await second_manager.connect(on_second, "user-1")
            await second_manager.connect(other_user, "user-2")

            await first_manager.notify_scan_started(
                "scan-1", "Project", user_id="user-1"
            )

            await _wait_for(lambda: on_second.scan_updates(), timeout=10.0)
            assert on_second.scan_updates()[0]["data"]["scan_id"] == "scan-1"
            assert other_user.scan_updates() == []
        finally:
            await first_manager.stop()
            await second_manager.stop()
            await first_redis.aclose()
            await second_redis.aclose()
