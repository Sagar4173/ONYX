"""Repository inspection endpoint for source-first project setup."""
import logging
from typing import List, Literal, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from models.user import User
from routes.dependencies import get_current_user
from services.infrastructure.project_service import ProjectService
from services.infrastructure.repository_credentials import RepositoryCredentialError
from services.infrastructure.repository_inspection import inspect_repository
from utils.rate_limit import limiter
from utils.repo_clone import RepoCloneError
from utils.scrub import scrub_text
from utils.url_redaction import has_embedded_credentials

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Projects - Repository"])

project_service = ProjectService()


class RepositoryInspectionRequest(BaseModel):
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


class InspectedRepositoryResponse(BaseModel):
    name: str
    full_name: str
    description: Optional[str] = None
    language: Optional[str] = None
    topics: List[str] = Field(default_factory=list)
    is_private: bool


class CategorySuggestionResponse(BaseModel):
    category: str
    custom_category: Optional[str] = None
    label: str
    reason: str


class RepositoryReadyResponse(BaseModel):
    status: Literal["ready"] = "ready"
    provider: Literal["github", "git"]
    visibility: Literal["public", "private"]
    credential_used: Literal[
        "none", "explicit_token", "saved_token", "github_connection"
    ]
    default_branch: Optional[str] = None
    branches: List[str] = Field(default_factory=list)
    branches_truncated: bool = False
    repository: Optional[InspectedRepositoryResponse] = None
    category_suggestion: Optional[CategorySuggestionResponse] = None


class RepositoryCredentialRequiredResponse(BaseModel):
    status: Literal["credential_required"] = "credential_required"
    reason: Literal[
        "authentication_required", "access_denied", "github_reconnect_required"
    ]
    provider: Literal["github", "git"]


class RepositoryUnreachableResponse(BaseModel):
    status: Literal["unreachable"] = "unreachable"
    reason: Literal["timeout", "network", "rate_limited", "provider_unavailable"]


RepositoryInspectionResponse = Union[
    RepositoryReadyResponse,
    RepositoryCredentialRequiredResponse,
    RepositoryUnreachableResponse,
]


@router.post("/repository/inspect", response_model=RepositoryInspectionResponse)
@limiter.limit("20/minute")
async def inspect_project_repository(
    request: Request,
    payload: RepositoryInspectionRequest,
    current_user: User = Depends(get_current_user),
):
    user_id = str(current_user.id)
    project = None
    if payload.project_id:
        project = await project_service.get_project_by_id(
            payload.project_id, user_id
        )
        if project is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found",
            )
        if not await project_service.user_has_permission(
            project, user_id, "manage_settings"
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to inspect this project's repository",
            )

    try:
        return await inspect_repository(
            payload.repository_url,
            access_token=payload.access_token,
            project=project,
            user_id=user_id,
        )
    except RepositoryCredentialError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None
    except RepoCloneError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=scrub_text(str(exc), limit=300),
        ) from None
    except Exception as exc:
        logger.error(
            "Repository inspection failed: %s",
            scrub_text(str(exc), limit=300),
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Repository inspection failed. Please try again later.",
        ) from None
