"""Fixed-host GitHub OAuth and REST client. Never logs codes or tokens."""
import base64
import hashlib
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode

import httpx

logger = logging.getLogger(__name__)

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API_BASE = "https://api.github.com"
GITHUB_SCOPE_LIST = ["repo", "read:user", "offline_access"]
GITHUB_SCOPES = " ".join(GITHUB_SCOPE_LIST)
GITHUB_ACCEPT = "application/vnd.github+json"
GITHUB_API_VERSION = "2022-11-28"


class GitHubOAuthError(Exception):
    """Safe GitHub integration failure."""


class GitHubAuthError(GitHubOAuthError):
    """GitHub rejected the token or credentials."""


class GitHubRateLimitError(GitHubOAuthError):
    """GitHub rate limit reached."""


class GitHubUnavailableError(GitHubOAuthError):
    """GitHub could not be reached or returned a server failure."""


@dataclass
class GitHubToken:
    access_token: str
    refresh_token: Optional[str]
    expires_at: Optional[datetime]
    refresh_token_expires_at: Optional[datetime]
    scopes: List[str]


@dataclass
class GitHubUser:
    id: str
    login: str
    avatar_url: Optional[str]


@dataclass
class GitHubRepository:
    id: str
    full_name: str
    html_url: str
    description: Optional[str]
    private: bool
    default_branch: Optional[str]
    language: Optional[str]
    topics: List[str]
    archived: bool
    updated_at: Optional[str]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def create_pkce_pair() -> Tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def build_authorize_url(
    client_id: str, redirect_uri: str, state: str, code_challenge: str
) -> str:
    query = urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": GITHUB_SCOPES,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"{GITHUB_AUTHORIZE_URL}?{query}"


class GitHubOAuthClient:
    def __init__(
        self,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        timeout: float = 10.0,
    ) -> None:
        self._transport = transport
        self._timeout = timeout

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        try:
            async with httpx.AsyncClient(
                transport=self._transport,
                timeout=self._timeout,
                follow_redirects=False,
            ) as client:
                return await client.request(method, url, **kwargs)
        except httpx.TimeoutException:
            logger.warning("GitHub request timed out: %s %s", method, url)
            raise GitHubUnavailableError("GitHub request timed out.") from None
        except httpx.HTTPError as exc:
            logger.warning(
                "GitHub request failed: %s %s (%s)", method, url, type(exc).__name__
            )
            raise GitHubUnavailableError("GitHub is unavailable right now.") from None

    def _raise_for_api_response(
        self, response: httpx.Response, *, allow_not_found: bool = False
    ) -> None:
        status = response.status_code
        if 200 <= status < 300:
            return
        if allow_not_found and status == 404:
            return
        if status == 401:
            raise GitHubAuthError("GitHub authentication failed. Reconnect GitHub.")
        if status == 429 or (
            status == 403
            and response.headers.get("x-ratelimit-remaining") == "0"
        ):
            raise GitHubRateLimitError("GitHub rate limit reached. Try again shortly.")
        if status == 403:
            raise GitHubAuthError("GitHub denied access to this resource.")
        if status >= 500:
            raise GitHubUnavailableError("GitHub is unavailable right now.")
        raise GitHubOAuthError("GitHub request could not be completed.")

    async def _token_request(self, data: Dict[str, str]) -> GitHubToken:
        response = await self._request(
            "POST",
            GITHUB_TOKEN_URL,
            data=data,
            headers={"Accept": "application/json"},
        )
        if response.status_code >= 400:
            self._raise_for_api_response(response)
        try:
            payload = response.json()
        except ValueError:
            raise GitHubUnavailableError("GitHub returned an invalid token response.") from None
        if not isinstance(payload, dict) or payload.get("error"):
            error_code = payload.get("error") if isinstance(payload, dict) else ""
            if error_code in ("bad_verification_code", "incorrect_client_credentials"):
                raise GitHubAuthError("GitHub rejected the authorization code.")
            raise GitHubOAuthError("GitHub did not return an access token.")
        access_token = payload.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise GitHubOAuthError("GitHub did not return an access token.")
        now = _utc_now()
        expires_in = payload.get("expires_in")
        refresh_expires_in = payload.get("refresh_token_expires_in")
        scopes = [
            scope.strip()
            for scope in str(payload.get("scope") or "").replace(",", " ").split()
            if scope.strip()
        ]
        refresh_token = payload.get("refresh_token")
        return GitHubToken(
            access_token=access_token,
            refresh_token=refresh_token if isinstance(refresh_token, str) and refresh_token else None,
            expires_at=now + timedelta(seconds=int(expires_in)) if isinstance(expires_in, (int, float)) else None,
            refresh_token_expires_at=(
                now + timedelta(seconds=int(refresh_expires_in))
                if isinstance(refresh_expires_in, (int, float))
                else None
            ),
            scopes=scopes,
        )

    async def exchange_code(
        self, *, code: str, code_verifier: str, redirect_uri: str, client_id: str, client_secret: str
    ) -> GitHubToken:
        return await self._token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "client_secret": client_secret,
                "code_verifier": code_verifier,
            }
        )

    async def refresh_access_token(
        self, *, refresh_token: str, client_id: str, client_secret: str
    ) -> GitHubToken:
        return await self._token_request(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client_id,
                "client_secret": client_secret,
            }
        )

    def _api_headers(self, access_token: Optional[str]) -> Dict[str, str]:
        headers = {"Accept": GITHUB_ACCEPT, "X-GitHub-Api-Version": GITHUB_API_VERSION}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        return headers

    async def get_user(self, access_token: str) -> GitHubUser:
        response = await self._request(
            "GET", f"{GITHUB_API_BASE}/user", headers=self._api_headers(access_token)
        )
        self._raise_for_api_response(response)
        try:
            payload = response.json()
            return GitHubUser(
                id=str(payload["id"]),
                login=str(payload["login"]),
                avatar_url=payload.get("avatar_url"),
            )
        except Exception:
            raise GitHubUnavailableError("GitHub returned an invalid user response.") from None

    async def get_repository(
        self, owner: str, repo: str, access_token: Optional[str] = None
    ) -> Optional[GitHubRepository]:
        response = await self._request(
            "GET",
            f"{GITHUB_API_BASE}/repos/{owner}/{repo}",
            headers=self._api_headers(access_token),
        )
        self._raise_for_api_response(response, allow_not_found=True)
        if response.status_code == 404:
            return None
        try:
            payload = response.json()
            return GitHubRepository(
                id=str(payload["id"]),
                full_name=str(payload["full_name"]),
                html_url=str(payload["html_url"]),
                description=payload.get("description"),
                private=bool(payload.get("private")),
                default_branch=payload.get("default_branch"),
                language=payload.get("language"),
                topics=list(payload.get("topics") or []),
                archived=bool(payload.get("archived")),
                updated_at=payload.get("updated_at"),
            )
        except Exception:
            raise GitHubUnavailableError("GitHub returned an invalid repository response.") from None

    async def list_repositories(
        self, access_token: str, page: int = 1
    ) -> Tuple[List[Dict[str, Any]], bool]:
        response = await self._request(
            "GET",
            f"{GITHUB_API_BASE}/user/repos",
            headers=self._api_headers(access_token),
            params={
                "affiliation": "owner,collaborator,organization_member",
                "per_page": 50,
                "page": page,
                "sort": "updated",
            },
        )
        self._raise_for_api_response(response)
        try:
            raw_items = response.json()
        except ValueError:
            raise GitHubUnavailableError("GitHub returned an invalid repository list.") from None
        if not isinstance(raw_items, list):
            raise GitHubUnavailableError("GitHub returned an invalid repository list.")
        items = [
            {
                "id": str(item["id"]),
                "full_name": str(item["full_name"]),
                "html_url": str(item["html_url"]),
                "description": item.get("description"),
                "private": bool(item.get("private")),
                "default_branch": item.get("default_branch"),
                "language": item.get("language"),
                "archived": bool(item.get("archived")),
                "updated_at": item.get("updated_at"),
            }
            for item in raw_items
            if isinstance(item, dict) and item.get("id") and item.get("full_name") and item.get("html_url")
        ]
        return items, len(raw_items) >= 50

    async def revoke_grant(
        self, access_token: str, client_id: str, client_secret: str
    ) -> bool:
        credentials = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode("ascii")
        try:
            response = await self._request(
                "DELETE",
                f"{GITHUB_API_BASE}/applications/{client_id}/grant",
                headers={
                    "Authorization": f"Basic {credentials}",
                    "Accept": GITHUB_ACCEPT,
                    "X-GitHub-Api-Version": GITHUB_API_VERSION,
                },
                json={"access_token": access_token},
            )
        except GitHubUnavailableError:
            return False
        return 200 <= response.status_code < 300
