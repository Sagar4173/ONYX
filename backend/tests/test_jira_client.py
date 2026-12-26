from tests.secret_fixtures import synthetic
import asyncio
import base64
import json
import socket

import httpx
import pytest

from services.integrations.jira_client import (
    MAX_RESPONSE_BYTES,
    JiraAuthError,
    JiraClient,
    JiraRequestError,
)
from services.integrations.jira_transport import (
    PinnedPublicTransport,
    _PinnedNetworkBackend,
)
from services.integrations.jira_url import JiraUrlError

SITE = "https://jira.example.com"
EMAIL = "security@example.com"
TOKEN = synthetic('super', '-secr', 'et-to', 'ken')


def public_resolver(host, port, type=socket.SOCK_STREAM):
    return [(socket.AF_INET, type, 6, "", ("93.184.216.34", port))]


def private_resolver(host, port, type=socket.SOCK_STREAM):
    return [(socket.AF_INET, type, 6, "", ("127.0.0.1", port))]


def client_with(handler, **kwargs):
    return JiraClient(
        SITE,
        EMAIL,
        TOKEN,
        transport=httpx.MockTransport(handler),
        resolver=public_resolver,
        **kwargs,
    )


@pytest.mark.asyncio
async def test_test_connection_uses_basic_auth_and_returns_identity():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "accountId": "acc-1",
                "displayName": "Security Bot",
                "emailAddress": EMAIL,
            },
        )

    identity = await client_with(handler).test_connection()

    assert identity.account_id == "acc-1"
    assert identity.display_name == "Security Bot"
    assert identity.email == EMAIL
    assert len(seen) == 1
    request = seen[0]
    assert request.method == "GET"
    assert str(request.url) == f"{SITE}/rest/api/2/myself"
    scheme, _, encoded = request.headers["authorization"].partition(" ")
    assert scheme.lower() == "basic"
    assert base64.b64decode(encoded).decode() == f"{EMAIL}:{TOKEN}"


@pytest.mark.asyncio
async def test_create_issue_posts_plain_text_fields():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(201, json={"id": "10001", "key": "SEC-42"})

    issue = await client_with(handler).create_issue(
        project_key="SEC",
        issue_type="Task",
        summary="Fix SQL injection",
        description="Line 10 interpolates a completion into SQL.",
    )

    assert issue.key == "SEC-42"
    assert issue.url == f"{SITE}/browse/SEC-42"
    assert len(seen) == 1
    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == f"{SITE}/rest/api/2/issue"
    payload = json.loads(request.read().decode())
    assert payload["fields"]["project"]["key"] == "SEC"
    assert payload["fields"]["issuetype"]["name"] == "Task"
    assert payload["fields"]["summary"] == "Fix SQL injection"


@pytest.mark.asyncio
async def test_context_path_is_preserved():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"accountId": "a", "displayName": "d"})

    client = JiraClient(
        "https://jira.example.com/jira",
        EMAIL,
        TOKEN,
        transport=httpx.MockTransport(handler),
        resolver=public_resolver,
    )
    await client.test_connection()

    assert str(seen[0].url) == "https://jira.example.com/jira/rest/api/2/myself"


@pytest.mark.asyncio
async def test_auth_failure_is_sanitized():
    def handler(request):
        return httpx.Response(
            401,
            json={"errorMessages": ["You do not have permission"]},
        )

    with pytest.raises(JiraAuthError) as excinfo:
        await client_with(handler).test_connection()

    assert TOKEN not in str(excinfo.value)
    assert "permission" not in str(excinfo.value).lower()


@pytest.mark.asyncio
async def test_request_failure_includes_safe_jira_message_and_status():
    def handler(request):
        return httpx.Response(
            400,
            json={
                "errorMessages": [],
                "errors": {"project": "project is required"},
            },
        )

    with pytest.raises(JiraRequestError) as excinfo:
        await client_with(handler).create_issue(
            project_key="SEC",
            issue_type="Task",
            summary="s",
            description="d",
        )

    error = excinfo.value
    assert error.status_code == 400
    assert "project is required" in str(error)
    assert TOKEN not in str(error)


@pytest.mark.asyncio
async def test_redirects_are_not_followed():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(
            302,
            headers={"location": "http://127.0.0.1:8000/health"},
        )

    with pytest.raises(JiraRequestError):
        await client_with(handler).test_connection()

    assert len(seen) == 1


@pytest.mark.asyncio
async def test_private_resolution_is_rejected_before_the_request():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={})

    client = JiraClient(
        SITE,
        EMAIL,
        TOKEN,
        transport=httpx.MockTransport(handler),
        resolver=private_resolver,
    )

    with pytest.raises(JiraUrlError):
        await client.test_connection()

    assert calls == []


def test_pinned_transport_installs_the_pinned_network_backend():
    transport = PinnedPublicTransport(addresses=["93.184.216.34"])

    assert isinstance(transport._pool._network_backend, _PinnedNetworkBackend)


@pytest.mark.asyncio
async def test_pinned_backend_dials_the_validated_address(monkeypatch):
    from services.integrations import jira_transport

    dialed = []

    async def fake_connect(self, host, port, **kwargs):
        dialed.append((host, port))
        return object()

    monkeypatch.setattr(
        jira_transport.AnyIOBackend,
        "connect_tcp",
        fake_connect,
    )

    backend = _PinnedNetworkBackend(["93.184.216.34"])
    await backend.connect_tcp("jira.example.com", 443)

    assert dialed == [("93.184.216.34", 443)]


@pytest.mark.asyncio
async def test_pinned_backend_falls_back_to_the_next_validated_address(monkeypatch):
    from services.integrations import jira_transport

    dialed = []

    async def fake_connect(self, host, port, **kwargs):
        dialed.append(host)
        if host == "93.184.216.34":
            raise OSError("unreachable")
        return object()

    monkeypatch.setattr(
        jira_transport.AnyIOBackend,
        "connect_tcp",
        fake_connect,
    )

    backend = _PinnedNetworkBackend(["93.184.216.34", "2606:4700::1111"])
    await backend.connect_tcp("jira.example.com", 443)

    assert dialed == ["93.184.216.34", "2606:4700::1111"]


@pytest.mark.asyncio
async def test_full_httpx_request_connects_only_to_the_pinned_address():
    seen = []

    async def handle(reader, writer):
        request = await reader.read(2048)
        seen.append(request)
        writer.write(
            b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok"
        )
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    # This host is guaranteed not to resolve, so only the pinned backend can
    # make the request succeed.
    url = f"http://pinned-test.onyx.invalid:{port}/health"

    try:
        transport = PinnedPublicTransport(addresses=["127.0.0.1"])
        async with httpx.AsyncClient(transport=transport) as client:
            response = await client.get(url)
    finally:
        server.close()
        await server.wait_closed()

    assert response.status_code == 200
    assert response.text == "ok"
    assert len(seen) == 1
    assert b"Host: pinned-test.onyx.invalid" in seen[0]


@pytest.mark.asyncio
async def test_timeout_becomes_a_sanitized_request_error():
    def handler(request):
        raise httpx.ReadTimeout("timed out", request=request)

    with pytest.raises(JiraRequestError) as excinfo:
        await client_with(handler).test_connection()

    assert TOKEN not in str(excinfo.value)
    assert excinfo.value.request_sent is True


@pytest.mark.asyncio
async def test_connect_failure_marks_the_request_as_not_sent():
    def handler(request):
        raise httpx.ConnectError("connect failed", request=request)

    with pytest.raises(JiraRequestError) as excinfo:
        await client_with(handler).test_connection()

    assert excinfo.value.request_sent is False


@pytest.mark.asyncio
async def test_invalid_json_becomes_a_request_error():
    def handler(request):
        return httpx.Response(200, text="<html>not json</html>")

    with pytest.raises(JiraRequestError):
        await client_with(handler).test_connection()


@pytest.mark.asyncio
async def test_long_summary_and_description_are_capped():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(201, json={"key": "SEC-1"})

    await client_with(handler).create_issue(
        project_key="SEC",
        issue_type="Task",
        summary="s" * 400,
        description="d" * 40_000,
    )

    payload = json.loads(seen[0].read().decode())["fields"]
    assert payload["summary"] == "s" * 255
    assert payload["description"] == "d" * 30_000


@pytest.mark.asyncio
async def test_create_issue_sends_only_valid_labels():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(201, json={"key": "SEC-1"})

    await client_with(handler).create_issue(
        project_key="SEC",
        summary="s",
        description="d",
        labels=["onyx-abc123", "not a label", "x" * 300],
    )

    labels = json.loads(seen[0].read().decode())["fields"]["labels"]
    assert labels == ["onyx-abc123"]


@pytest.mark.asyncio
async def test_find_issue_by_label_queries_jql_and_returns_the_key():
    seen = []

    def handler(request):
        seen.append(request)
        assert request.method == "GET"
        assert request.url.path == "/rest/api/2/search"
        assert request.url.params["jql"] == 'labels = "onyx-abc123"'
        return httpx.Response(200, json={"issues": [{"key": "SEC-3"}]})

    issue = await client_with(handler).find_issue_by_label("onyx-abc123")

    assert issue.key == "SEC-3"
    assert issue.url == f"{SITE}/browse/SEC-3"
    assert len(seen) == 1


@pytest.mark.asyncio
async def test_find_issue_by_label_returns_none_when_no_match():
    def handler(request):
        return httpx.Response(200, json={"issues": []})

    assert await client_with(handler).find_issue_by_label("onyx-abc123") is None


@pytest.mark.asyncio
async def test_find_issue_by_label_rejects_invalid_labels():
    def handler(request):  # pragma: no cover - must not be called
        raise AssertionError("request should not be sent")

    with pytest.raises(ValueError):
        await client_with(handler).find_issue_by_label('bad" label')


@pytest.mark.asyncio
async def test_dns_resolution_timeout_is_rejected_before_the_request(monkeypatch):
    from services.integrations import jira_client

    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={})

    async def fake_wait_for(awaitable, timeout):
        awaitable.close()
        raise TimeoutError

    monkeypatch.setattr(jira_client.asyncio, "wait_for", fake_wait_for)

    client = JiraClient(
        SITE,
        EMAIL,
        TOKEN,
        transport=httpx.MockTransport(handler),
        resolver=public_resolver,
    )

    with pytest.raises(JiraUrlError):
        await client.test_connection()

    assert calls == []


@pytest.mark.asyncio
async def test_oversized_response_body_is_rejected():
    def handler(request):
        return httpx.Response(200, content=b"x" * (MAX_RESPONSE_BYTES + 1))

    with pytest.raises(JiraRequestError) as excinfo:
        await client_with(handler).test_connection()

    assert "oversized" in str(excinfo.value)


@pytest.mark.asyncio
async def test_declared_oversized_content_length_is_rejected():
    def handler(request):
        return httpx.Response(
            200,
            headers={"content-length": str(MAX_RESPONSE_BYTES + 1)},
            content=b"{}",
        )

    with pytest.raises(JiraRequestError) as excinfo:
        await client_with(handler).test_connection()

    assert "oversized" in str(excinfo.value)


@pytest.mark.asyncio
async def test_oversized_streamed_body_without_content_length_is_rejected():
    class FakeResponse:
        headers = {}

        async def aiter_bytes(self):
            yield b"x" * (MAX_RESPONSE_BYTES + 1)

    with pytest.raises(JiraRequestError) as excinfo:
        await JiraClient._read_limited(FakeResponse())

    assert "oversized" in str(excinfo.value)


@pytest.mark.asyncio
async def test_issue_key_is_url_quoted():
    def handler(request):
        return httpx.Response(201, json={"key": "SEC-1"})

    issue = await client_with(handler).create_issue(
        project_key="SEC",
        issue_type="Task",
        summary="s",
        description="d",
    )
    assert issue.key == "SEC-1"
    assert issue.url.endswith("/browse/SEC-1")
