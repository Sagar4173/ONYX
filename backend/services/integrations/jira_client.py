"""Minimal Jira REST API v2 client for user-initiated issue creation."""

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlsplit

import httpx

from .jira_transport import PinnedPublicTransport
from .jira_url import JiraUrlError, normalize_jira_site, resolve_public_addresses

logger = logging.getLogger(__name__)

MAX_SUMMARY_LENGTH = 255
MAX_DESCRIPTION_LENGTH = 30_000
MAX_RESPONSE_BYTES = 1_000_000
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")
_LABEL = re.compile(r"^[A-Za-z0-9_-]{1,255}$")


class JiraError(Exception):
    """Base class for sanitized Jira failures."""


class JiraAuthError(JiraError):
    """Jira rejected the stored credentials."""


class JiraRequestError(JiraError):
    """A Jira request failed for a non-authentication reason.

    ``request_sent`` is False only when the request provably never left the
    process (DNS, connect, or pool failure). Ambiguous outcomes keep it True so
    callers do not treat a possibly-created issue as absent.
    """

    def __init__(
        self,
        message: str,
        status_code: Optional[int] = None,
        request_sent: bool = True,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.request_sent = request_sent


@dataclass(frozen=True)
class JiraIdentity:
    account_id: str
    display_name: str
    email: str


@dataclass(frozen=True)
class JiraIssue:
    key: str
    url: str


def _sanitize(value: str, secret: str) -> str:
    text = _CONTROL_CHARACTERS.sub(" ", str(value or ""))
    if secret:
        text = text.replace(secret, "[redacted]")
    return text.strip()[:300]


def _safe_error_message(status_code: int, body: bytes, secret: str) -> str:
    messages = []
    try:
        payload = json.loads(body)
    except ValueError:
        payload = None

    if isinstance(payload, dict):
        for message in payload.get("errorMessages") or []:
            messages.append(str(message))
        errors = payload.get("errors")
        if isinstance(errors, dict):
            messages.extend(str(value) for value in errors.values())
    if messages:
        return _sanitize("; ".join(messages), secret)
    return f"Jira request failed with status {status_code}"


class JiraClient:
    """Talk to one Jira site with one user's API token.

    Redirects are disabled, the host is resolved and checked for private
    addresses immediately before every request, and failures never include the
    Authorization header or the API token.
    """

    def __init__(
        self,
        site_url: str,
        email: str,
        api_token: str,
        *,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        timeout: float = 15.0,
        resolver=None,
    ):
        self.site_url = normalize_jira_site(site_url)
        split = urlsplit(self.site_url)
        self._host = split.hostname or ""
        self._port = split.port or 443
        self.email = email.strip()
        self.api_token = api_token
        self._transport = transport
        self._timeout = timeout
        self._resolver = resolver

    async def test_connection(self) -> JiraIdentity:
        data = await self._request("GET", "/rest/api/2/myself")
        return JiraIdentity(
            account_id=str(data.get("accountId") or ""),
            display_name=str(data.get("displayName") or ""),
            email=str(data.get("emailAddress") or self.email),
        )

    async def create_issue(
        self,
        *,
        project_key: str,
        issue_type: str = "Task",
        summary: str,
        description: str,
        priority: Optional[str] = None,
        labels: Optional[List[str]] = None,
    ) -> JiraIssue:
        fields: Dict[str, Any] = {
            "project": {"key": project_key},
            "issuetype": {"name": issue_type},
            "summary": summary[:MAX_SUMMARY_LENGTH],
            "description": description[:MAX_DESCRIPTION_LENGTH],
        }
        if priority:
            fields["priority"] = {"name": priority}
        if labels:
            cleaned = [label for label in labels if _LABEL.match(label)]
            if cleaned:
                fields["labels"] = cleaned[:10]

        data = await self._request(
            "POST",
            "/rest/api/2/issue",
            json={"fields": fields},
        )
        key = str(data.get("key") or "")
        if not key:
            raise JiraRequestError("Jira did not return an issue key")
        return JiraIssue(
            key=key,
            url=f"{self.site_url}/browse/{quote(key, safe='')}",
        )

    async def find_issue_by_label(self, label: str) -> Optional[JiraIssue]:
        """Return an existing issue carrying the deterministic ONYX marker."""
        if not _LABEL.match(label):
            raise ValueError("Invalid Jira label")

        data = await self._request(
            "GET",
            "/rest/api/2/search",
            params={
                "jql": f'labels = "{label}"',
                "fields": "key",
                "maxResults": 1,
            },
        )
        issues = data.get("issues")
        if not isinstance(issues, list) or not issues:
            return None
        first = issues[0]
        key = str(first.get("key") or "") if isinstance(first, dict) else ""
        if not key:
            return None
        return JiraIssue(
            key=key,
            url=f"{self.site_url}/browse/{quote(key, safe='')}",
        )

    async def _validated_addresses(self) -> List[str]:
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(
                    resolve_public_addresses,
                    self._host,
                    self._port,
                    self._resolver,
                ),
                timeout=min(self._timeout, 5.0),
            )
        except TimeoutError as exc:
            raise JiraUrlError(
                "Jira site URL must resolve to a public address"
            ) from exc

    async def _request(self, method: str, path: str, **kwargs) -> Dict[str, Any]:
        addresses = await self._validated_addresses()
        url = f"{self.site_url}{path}"

        client_kwargs: Dict[str, Any] = {
            "auth": (self.email, self.api_token),
            "follow_redirects": False,
            "timeout": self._timeout,
        }
        if self._transport is not None:
            client_kwargs["transport"] = self._transport
        else:
            client_kwargs["transport"] = PinnedPublicTransport(addresses=addresses)

        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                async with client.stream(method, url, **kwargs) as response:
                    status_code = response.status_code
                    body = await self._read_limited(response)
        except JiraRequestError:
            raise
        except httpx.PoolTimeout as exc:
            raise JiraRequestError(
                "Jira request timed out",
                request_sent=False,
            ) from exc
        except httpx.ConnectTimeout as exc:
            raise JiraRequestError(
                "Jira request timed out",
                request_sent=False,
            ) from exc
        except httpx.ConnectError as exc:
            raise JiraRequestError(
                "Could not reach Jira",
                request_sent=False,
            ) from exc
        except httpx.TimeoutException as exc:
            raise JiraRequestError("Jira request timed out") from exc
        except httpx.HTTPError as exc:
            raise JiraRequestError("Could not reach Jira") from exc

        if status_code in (401, 403):
            raise JiraAuthError("Jira rejected the credentials")
        if 300 <= status_code < 400:
            raise JiraRequestError(
                "Jira returned an unexpected redirect",
                status_code=status_code,
            )
        if status_code >= 400:
            raise JiraRequestError(
                _safe_error_message(status_code, body, self.api_token),
                status_code=status_code,
            )

        try:
            data = json.loads(body)
        except ValueError:
            raise JiraRequestError("Jira returned an invalid response")
        if not isinstance(data, dict):
            raise JiraRequestError("Jira returned an invalid response")
        return data

    @staticmethod
    async def _read_limited(response: httpx.Response) -> bytes:
        """Read at most MAX_RESPONSE_BYTES from a streaming Jira response."""
        declared = response.headers.get("content-length")
        if declared:
            try:
                if int(declared) > MAX_RESPONSE_BYTES:
                    raise JiraRequestError("Jira returned an oversized response")
            except ValueError:
                # Malformed or unavailable input; ignore this recoverable error and continue.
                pass

        chunks = []
        total = 0
        async for chunk in response.aiter_bytes():
            total += len(chunk)
            if total > MAX_RESPONSE_BYTES:
                raise JiraRequestError("Jira returned an oversized response")
            chunks.append(chunk)
        return b"".join(chunks)
