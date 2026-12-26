"""GitHub App webhook, gate configuration, and installation routes."""
import asyncio
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pymongo.errors import DuplicateKeyError

from config import settings
from database import require_beanie
from models.github_app import (
    GitHubGateConfig,
    GitHubGateConfigRequest,
    GitHubGateConfigResponse,
    GitHubInstallation,
    GitHubInstallationResponse,
)
from models.project import Project
from models.user import User
from routes.dependencies import get_current_user, require_admin
from services.github_app import service as github_service
from services.github_app.client import (
    GitHubAppError,
    app_is_configured,
    github_app_client,
)
from services.infrastructure.project_service import ProjectService
from utils.datetime_utils import utc_now
from utils.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_beanie)])
_background_tasks: set[asyncio.Task] = set()
project_service = ProjectService()


def _ensure_app_enabled() -> None:
    if not settings.github_app_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub App integration is disabled",
        )


def _ensure_webhook_configured() -> None:
    if not app_is_configured(require_webhook_secret=True):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub App integration is not configured",
        )


def _start_background(coro) -> None:
    """Keep a strong reference so the task is not garbage collected."""
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


async def _require_manage_settings(
    project_id: str, user: User
) -> Project:
    try:
        project = await Project.get(project_id)
    except Exception:
        project = None
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    if not await project_service.user_has_permission(
        project, str(user.id), "manage_settings"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing project manage_settings permission",
        )
    return project


def _config_response(config: GitHubGateConfig) -> GitHubGateConfigResponse:
    return GitHubGateConfigResponse(
        project_id=config.project_id,
        installation_id=config.installation_id,
        repository_full_name=config.repository_full_name,
        enabled=config.enabled,
        policy=config.policy,
        check_name=config.check_name,
        updated_at=config.updated_at,
    )


def _installation_response(
    installation: GitHubInstallation,
) -> GitHubInstallationResponse:
    return GitHubInstallationResponse(
        installation_id=installation.installation_id,
        account_login=installation.account_login,
        account_type=installation.account_type,
        repository_selection=installation.repository_selection,
        suspended=installation.suspended_at is not None,
        updated_at=installation.updated_at,
    )


@router.post("/github/webhook")
@limiter.limit("300/minute")
async def github_webhook(request: Request):
    _ensure_webhook_configured()
    raw_body = await request.body()
    if len(raw_body) > settings.github_webhook_max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Webhook payload too large",
        )

    signature = request.headers.get("x-hub-signature-256")
    if not github_service.verify_signature(raw_body, signature):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    event = request.headers.get("x-github-event")
    delivery_id = request.headers.get("x-github-delivery")
    if not github_service.valid_event_name(event or "") or not (
        github_service.valid_delivery_id(delivery_id or "")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid GitHub webhook headers",
        )

    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook payload",
        ) from None
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook payload",
        )

    try:
        result = await github_service.handle_webhook(
            event, delivery_id, payload
        )
    except github_service.WebhookProcessingError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Webhook processing failed",
        ) from None

    if result.should_start and result.gate_id:
        _start_background(
            github_service.start_github_gate(
                result.gate_id, result.delivery_id
            )
        )

    body = {"status": result.status}
    if result.status == "accepted" and result.gate_id:
        body["gate_id"] = result.gate_id
    return JSONResponse(status_code=status.HTTP_202_ACCEPTED, content=body)


@router.get(
    "/github/gate-config/{project_id}",
    response_model=GitHubGateConfigResponse,
)
@limiter.limit("30/minute")
async def get_gate_config(
    request: Request,
    project_id: str,
    current_user: User = Depends(get_current_user),
):
    _ensure_app_enabled()
    await _require_manage_settings(project_id, current_user)
    config = await GitHubGateConfig.find_one(
        {"project_id": project_id}
    )
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="GitHub gate config not found",
        )
    return _config_response(config)


@router.put(
    "/github/gate-config/{project_id}",
    response_model=GitHubGateConfigResponse,
)
@limiter.limit("30/minute")
async def put_gate_config(
    request: Request,
    project_id: str,
    payload: GitHubGateConfigRequest,
    current_user: User = Depends(get_current_user),
):
    _ensure_app_enabled()
    project = await _require_manage_settings(project_id, current_user)
    if project.repository is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub gate configuration requires a repository project.",
        )

    try:
        derived = github_service.derive_repository_full_name(
            project.repository.url
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    if (
        payload.repository_full_name is not None
        and payload.repository_full_name != derived
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Repository name does not match the project URL",
        )

    if payload.enabled:
        installation = await GitHubInstallation.find_one(
            {"installation_id": payload.installation_id}
        )
        if installation is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="GitHub App installation not found",
            )
        if installation.suspended_at is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="GitHub App installation is suspended",
            )
        try:
            await github_app_client.get_repository(
                derived, payload.installation_id
            )
        except GitHubAppError as exc:
            if exc.status_code in (403, 404, 422):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Installation cannot read this repository",
                ) from exc
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="GitHub App request failed",
            ) from exc

    existing = await GitHubGateConfig.find_one(
        {"project_id": project_id}
    )
    if existing is None:
        config = GitHubGateConfig(
            project_id=project_id,
            installation_id=payload.installation_id,
            repository_full_name=derived,
            enabled=payload.enabled,
            policy=payload.policy,
            check_name=payload.check_name,
            created_by=str(current_user.id),
            updated_by=str(current_user.id),
        )
        try:
            await config.insert()
        except DuplicateKeyError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Repository is already configured for another project",
            ) from None
    else:
        existing.installation_id = payload.installation_id
        existing.repository_full_name = derived
        existing.enabled = payload.enabled
        existing.policy = payload.policy
        existing.check_name = payload.check_name
        existing.updated_by = str(current_user.id)
        existing.updated_at = utc_now()
        try:
            await existing.save()
        except DuplicateKeyError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Repository is already configured for another project",
            ) from None
        config = existing

    return _config_response(config)


@router.delete(
    "/github/gate-config/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
@limiter.limit("30/minute")
async def delete_gate_config(
    request: Request,
    project_id: str,
    current_user: User = Depends(get_current_user),
):
    _ensure_app_enabled()
    await _require_manage_settings(project_id, current_user)
    config = await GitHubGateConfig.find_one(
        {"project_id": project_id}
    )
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="GitHub gate config not found",
        )
    await config.delete()
    return None


@router.get(
    "/github/installations",
    response_model=list[GitHubInstallationResponse],
)
@limiter.limit("30/minute")
async def list_installations(
    request: Request,
    current_user: User = Depends(require_admin),
):
    _ensure_app_enabled()
    items = await GitHubInstallation.find_all().to_list()
    return [_installation_response(item) for item in items]


@router.post("/github/installations/sync")
@limiter.limit("5/minute")
async def sync_installations(
    request: Request,
    current_user: User = Depends(require_admin),
):
    _ensure_app_enabled()
    try:
        count = await github_service.sync_installations()
    except GitHubAppError as exc:
        logger.warning(
            "GitHub installation sync failed: %s",
            exc.safe_message,
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="GitHub App request failed",
        ) from exc
    return {"synced": count}
