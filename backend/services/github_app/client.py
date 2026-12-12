"""Minimal GitHub App REST client for the ONYX gate."""
import asyncio
import email.utils
import logging
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
import jwt

from config import settings
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

_API_ACCEPT = "application/vnd.github+json"
_API_VERSION = "2022-11-28"
_MAX_RETRIES = 3
_MAX_RETRY_SECONDS = 5.0


class GitHubAppError(Exception):
    """A safe, user-facing GitHub App failure."""

    def __init__(
        self, status_code: Optional[int] = None, safe_message: str = "GitHub App request failed"
    ):
        self.status_code = status_code
        self.safe_message = safe_message
        super().__init__(safe_message)


class GitHubAppConfigError(GitHubAppError):
    """The App is not configured or its private key is invalid."""

    def __init__(self, message: str):
        super().__init__(None, message)


def app_is_configured(*, require_webhook_secret: bool = False) -> bool:
    configured = bool(
        settings.github_app_enabled
        and settings.github_app_id
        and settings.github_app_private_key
    )
    if require_webhook_secret:
        configured = configured and bool(settings.github_webhook_secret)
    return configured


def _normalize_private_key(value: str) -> str:
    return value.replace("\\n", "\n").strip()


def _api_url() -> str:
    return settings.github_api_url.rstrip("/")


def _http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=10.0, follow_redirects=False)


def _safe_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except Exception:
        payload = None
    message = payload.get("message") if isinstance(payload, dict) else None
    if not isinstance(message, str) or not message:
        message = f"GitHub API request failed with status {response.status_code}"
    return scrub_text(message, limit=300) or "GitHub API request failed"


def _is_rate_limited(response: httpx.Response) -> bool:
    return (
        response.headers.get("retry-after") is not None
        or response.headers.get("x-ratelimit-remaining") == "0"
    )


def _retry_after_seconds(response: httpx.Response) -> Optional[float]:
    value = response.headers.get("retry-after")
    if not value:
        return None
    try:
        return min(max(float(value), 0.0), _MAX_RETRY_SECONDS)
    except ValueError:
        try:
            when = email.utils.parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        delay = (when - datetime.now(timezone.utc)).total_seconds()
        return min(max(delay, 0.0), _MAX_RETRY_SECONDS)


class GitHubAppClient:
    """Small client with an in-memory installation token cache."""

    def __init__(self):
        self._token_cache: Dict[int, tuple[str, float]] = {}
        self._token_lock = asyncio.Lock()

    def build_app_jwt(self) -> str:
        if not settings.github_app_id or not settings.github_app_private_key:
            raise GitHubAppConfigError("GitHub App is not configured")
        private_key = _normalize_private_key(settings.github_app_private_key)
        now = int(time.time())
        claims = {
            "iat": now - 60,
            "exp": now + 540,
            "iss": str(settings.github_app_id),
        }
        try:
            return jwt.encode(claims, private_key, algorithm="RS256")
        except Exception as exc:
            logger.error("GitHub App JWT signing failed: %s", type(exc).__name__)
            raise GitHubAppConfigError("GitHub App private key is invalid") from None

    def invalidate_installation_token(self, installation_id: int) -> None:
        self._token_cache.pop(int(installation_id), None)

    async def get_installation_token(self, installation_id: int) -> str:
        key = int(installation_id)
        cached = self._token_cache.get(key)
        if cached and cached[1] - time.time() > 60:
            return cached[0]

        async with self._token_lock:
            cached = self._token_cache.get(key)
            if cached and cached[1] - time.time() > 60:
                return cached[0]

            app_jwt = self.build_app_jwt()
            try:
                data = await self._request(
                    "POST",
                    f"/app/installations/{key}/access_tokens",
                    token=app_jwt,
                )
            except GitHubAppError as exc:
                if exc.status_code in (401, 403, 404):
                    self.invalidate_installation_token(key)
                raise

            token = data.get("token") if isinstance(data, dict) else None
            expires_at = data.get("expires_at") if isinstance(data, dict) else None
            if not isinstance(token, str) or not token or not isinstance(expires_at, str):
                raise GitHubAppError(None, "GitHub App token response was invalid")
            try:
                expires = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            except ValueError:
                raise GitHubAppError(None, "GitHub App token expiry was invalid") from None
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            self._token_cache[key] = (token, expires.timestamp())
            return token

    async def _request(
        self,
        method: str,
        path: str,
        *,
        token: str,
        json: Optional[dict] = None,
        params: Optional[dict] = None,
    ) -> Any:
        url = path if path.startswith("http") else f"{_api_url()}{path}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": _API_ACCEPT,
            "X-GitHub-Api-Version": _API_VERSION,
            "User-Agent": "onyx-security-gate",
        }
        last_error: Optional[GitHubAppError] = None

        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                async with _http_client() as http:
                    response = await http.request(
                        method, url, headers=headers, json=json, params=params
                    )
            except httpx.TransportError:
                last_error = GitHubAppError(None, "GitHub API is unreachable")
                if attempt == _MAX_RETRIES:
                    break
                await asyncio.sleep(min(2 ** (attempt - 1), _MAX_RETRY_SECONDS))
                continue

            if 200 <= response.status_code < 300:
                if not response.content:
                    return {}
                try:
                    return response.json()
                except ValueError:
                    raise GitHubAppError(
                        response.status_code, "GitHub API returned invalid JSON"
                    ) from None

            retryable = (
                response.status_code == 429
                or response.status_code >= 500
                or (
                    response.status_code == 403
                    and _is_rate_limited(response)
                )
            )
            if not retryable:
                raise GitHubAppError(
                    response.status_code, _safe_message(response)
                )

            last_error = GitHubAppError(
                response.status_code, _safe_message(response)
            )
            if attempt == _MAX_RETRIES:
                break
            delay = _retry_after_seconds(response)
            if delay is None:
                delay = min(2 ** (attempt - 1), _MAX_RETRY_SECONDS)
            await asyncio.sleep(delay)

        raise last_error or GitHubAppError(None, "GitHub API request failed")

    async def _installation_request(
        self,
        method: str,
        path: str,
        installation_id: int,
        *,
        json: Optional[dict] = None,
        params: Optional[dict] = None,
    ) -> Any:
        token = await self.get_installation_token(installation_id)
        try:
            return await self._request(
                method, path, token=token, json=json, params=params
            )
        except GitHubAppError as exc:
            if exc.status_code != 401:
                raise
            self.invalidate_installation_token(installation_id)
            token = await self.get_installation_token(installation_id)
            return await self._request(
                method, path, token=token, json=json, params=params
            )

    async def get_installation(self, installation_id: int) -> Dict[str, Any]:
        return await self._request(
            "GET",
            f"/app/installations/{int(installation_id)}",
            token=self.build_app_jwt(),
        )

    async def list_installations(self) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for page in range(1, 11):
            data = await self._request(
                "GET",
                "/app/installations",
                token=self.build_app_jwt(),
                params={"per_page": 100, "page": page},
            )
            if not isinstance(data, list):
                raise GitHubAppError(None, "GitHub App returned an invalid installation list")
            results.extend(item for item in data if isinstance(item, dict))
            if len(data) < 100:
                return results
        raise GitHubAppError(None, "GitHub App installation listing exceeded the page limit")

    async def get_repository(
        self, full_name: str, installation_id: int
    ) -> Dict[str, Any]:
        return await self._installation_request(
            "GET", f"/repos/{full_name}", installation_id
        )

    async def create_check_run(
        self, full_name: str, installation_id: int, payload: dict
    ) -> Dict[str, Any]:
        return await self._installation_request(
            "POST",
            f"/repos/{full_name}/check-runs",
            installation_id,
            json=payload,
        )

    async def update_check_run(
        self,
        full_name: str,
        installation_id: int,
        check_run_id: int,
        payload: dict,
    ) -> Dict[str, Any]:
        return await self._installation_request(
            "PATCH",
            f"/repos/{full_name}/check-runs/{int(check_run_id)}",
            installation_id,
            json=payload,
        )

    async def list_check_runs(
        self,
        full_name: str,
        installation_id: int,
        ref: str,
        check_name: str,
    ) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for page in range(1, 6):
            data = await self._installation_request(
                "GET",
                f"/repos/{full_name}/commits/{ref}/check-runs",
                installation_id,
                params={
                    "per_page": 100,
                    "filter": "all",
                    "check_name": check_name,
                    "page": page,
                },
            )
            items = data.get("check_runs") if isinstance(data, dict) else None
            if not isinstance(items, list):
                raise GitHubAppError(None, "GitHub returned an invalid check-run list")
            results.extend(item for item in items if isinstance(item, dict))
            if len(items) < 100:
                return results
        raise GitHubAppError(None, "GitHub check-run listing exceeded the page limit")


github_app_client = GitHubAppClient()
