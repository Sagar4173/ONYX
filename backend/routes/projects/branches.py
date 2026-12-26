"""Repository branch discovery endpoint for project setup forms."""
import asyncio
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from models.user import User
from routes.dependencies import get_current_user
from services.infrastructure.project_service import ProjectService
from services.infrastructure.repository_credentials import (
    RECONNECT_REQUIRED_MESSAGE,
    RepositoryCredentialError,
    resolve_project_read_credential,
)
from utils.rate_limit import limiter
from utils.repo_branches import list_remote_branches
from utils.repo_clone import RepoCloneError
from utils.scrub import scrub_text
from utils.url_redaction import has_embedded_credentials

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Projects - Repository"])

project_service = ProjectService()


class RepositoryBranchesRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    repository_url: str = Field(..., min_length=1, max_length=2048)
    access_token: Optional[str] = Field(default=None, max_length=1024)
    project_id: Optional[str] = Field(default=None, max_length=128)

    @field_validator("repository_url")
    @classmethod
    def _reject_embedded_credentials(cls, value: str) -> str:
        if has_embedded_credentials(value):
            raise ValueError(
                "Repository URL must not embed credentials; use access_token instead"
            )
        return value


class RepositoryBranchesResponse(BaseModel):
    default_branch: Optional[str]
    branches: List[str]
    branches_truncated: bool = False


async def _resolve_access_token(
    payload: RepositoryBranchesRequest, current_user: User
) -> Optional[str]:
    """Use a project's saved token only for the same repository URL."""
    if payload.access_token:
        return payload.access_token
    if not payload.project_id:
        return None

    project = await project_service.get_project_by_id(
        payload.project_id, str(current_user.id)
    )
    if project is None:
        return None
    if not await project_service.user_has_permission(
        project, str(current_user.id), "scan"
    ):
        return None

    repository = project.repository
    if repository is None or (repository.url or "").strip() != payload.repository_url:
        return None
    resolved = await resolve_project_read_credential(project)
    if resolved.issue:
        raise RepositoryCredentialError(RECONNECT_REQUIRED_MESSAGE)
    return resolved.token


@router.post("/repository/branches", response_model=RepositoryBranchesResponse)
@limiter.limit("30/minute")
async def get_repository_branches(
    request: Request,
    payload: RepositoryBranchesRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        token = await _resolve_access_token(payload, current_user)
    except RepositoryCredentialError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None
    try:
        result = await asyncio.to_thread(
            list_remote_branches, payload.repository_url, token
        )
    except RepoCloneError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=scrub_text(str(exc), limit=300),
        ) from None
    except Exception as exc:
        logger.error(
            "Repository branch lookup failed: %s",
            scrub_text(str(exc), limit=300),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Repository branch lookup failed. Please try again later.",
        ) from None
    return RepositoryBranchesResponse(
        default_branch=result.get("default_branch"),
        branches=list(result.get("branches") or []),
        branches_truncated=bool(result.get("branches_truncated", False)),
    )
