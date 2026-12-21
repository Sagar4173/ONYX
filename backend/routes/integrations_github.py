"""Read-only GitHub OAuth connection routes."""
import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field

from config import settings
from models.user import User
from routes.dependencies import get_current_user
from services.integrations.github_oauth_client import (
    GitHubOAuthError,
    GitHubRateLimitError,
    GitHubUnavailableError,
)
from services.integrations.github_oauth_service import (
    GitHubDisconnectConfirmationRequired,
    GitHubOAuthNotConfigured,
    GitHubOAuthService,
    GitHubOAuthValidationError,
    GitHubReconnectRequired,
    get_github_oauth_service,
    validate_return_to,
)
from utils.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/integrations/github", tags=["Integrations"])

_CALLBACK_RESULT_CODES = {
    "connected",
    "unavailable",
    "state_invalid",
    "access_denied",
    "exchange_failed",
    "insufficient_scope",
}

_OAUTH_BROWSER_COOKIE = "onyx_github_oauth"
_OAUTH_COOKIE_PATH = "/api/integrations/github/callback"
_OAUTH_COOKIE_MAX_AGE = 600


def _oauth_cookie_secure() -> bool:
    return (
        settings.github_oauth_redirect_uri.strip().lower().startswith("https://")
        or settings.environment.lower() == "production"
    )


class ConnectPayload(BaseModel):
    return_to: Optional[str] = Field(None, max_length=256)


class DisconnectPayload(BaseModel):
    confirm: bool = False


def _service() -> GitHubOAuthService:
    return get_github_oauth_service()


def _callback_redirect(return_to: str, query: str) -> RedirectResponse:
    try:
        safe_return = validate_return_to(return_to)
    except GitHubOAuthValidationError:
        safe_return = "/projects/new"
    separator = "&" if "?" in safe_return else "?"
    target = f"{settings.frontend_url.rstrip('/')}{safe_return}{separator}{query}"
    response = RedirectResponse(url=target, status_code=302)
    response.delete_cookie(key=_OAUTH_BROWSER_COOKIE, path=_OAUTH_COOKIE_PATH)
    return response


def _service_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, GitHubOAuthNotConfigured):
        return HTTPException(status_code=503, detail="GitHub connection is not configured.")
    if isinstance(exc, GitHubOAuthValidationError):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, GitHubReconnectRequired):
        return HTTPException(status_code=409, detail="Reconnect GitHub to continue.")
    if isinstance(exc, GitHubRateLimitError):
        return HTTPException(status_code=429, detail="GitHub rate limit reached. Try again later.")
    if isinstance(exc, GitHubUnavailableError):
        return HTTPException(status_code=503, detail="GitHub is temporarily unavailable.")
    if isinstance(exc, GitHubOAuthError):
        return HTTPException(status_code=502, detail="GitHub request failed.")
    return HTTPException(status_code=500, detail="Unexpected GitHub integration error.")


@router.get("/status")
@limiter.limit("60/minute")
async def github_connection_status(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    return await _service().get_status(current_user.id)


@router.post("/connect")
@limiter.limit("10/minute")
async def connect_github(
    request: Request,
    payload: ConnectPayload,
    response: Response,
    current_user: User = Depends(get_current_user),
) -> Dict[str, str]:
    try:
        authorize_url, browser_nonce = await _service().start_connect(
            current_user.id, payload.return_to
        )
    except Exception as exc:
        raise _service_http_error(exc) from None
    response.set_cookie(
        key=_OAUTH_BROWSER_COOKIE,
        value=browser_nonce,
        max_age=_OAUTH_COOKIE_MAX_AGE,
        httponly=True,
        secure=_oauth_cookie_secure(),
        samesite="lax",
        path=_OAUTH_COOKIE_PATH,
    )
    return {"authorize_url": authorize_url}


@router.get("/callback")
@limiter.limit("30/minute")
async def github_oauth_callback(
    request: Request,
    code: Optional[str] = Query(None, max_length=512),
    state: Optional[str] = Query(None, max_length=512),
    error: Optional[str] = Query(None, max_length=128),
) -> RedirectResponse:
    try:
        return_to, result_code = await _service().handle_callback(
            code,
            state,
            error,
            request.cookies.get(_OAUTH_BROWSER_COOKIE),
        )
    except Exception as exc:
        logger.warning("GitHub OAuth callback failed (%s)", type(exc).__name__)
        return _callback_redirect("/projects/new", "github=error&code=exchange_failed")
    safe_code = result_code if result_code in _CALLBACK_RESULT_CODES else "exchange_failed"
    if safe_code == "connected":
        return _callback_redirect(return_to, "github=connected")
    return _callback_redirect(return_to, f"github=error&code={safe_code}")


@router.get("/repositories")
@limiter.limit("30/minute")
async def list_github_repositories(
    request: Request,
    page: int = Query(1, ge=1),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return await _service().list_repositories(current_user.id, page)
    except Exception as exc:
        raise _service_http_error(exc) from None


@router.post("/disconnect")
@limiter.limit("5/minute")
async def disconnect_github(
    request: Request,
    payload: DisconnectPayload,
    current_user: User = Depends(get_current_user),
):
    try:
        result = await _service().disconnect(current_user.id, payload.confirm)
    except GitHubDisconnectConfirmationRequired as exc:
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Projects depend on this GitHub connection.",
                "code": "dependent_projects",
                "dependent_projects": exc.dependent_projects,
            },
        )
    except Exception as exc:
        raise _service_http_error(exc) from None
    return result
