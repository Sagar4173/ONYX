"""Project-scoped secret detection history and accountable response workflow."""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from models.project import Project
from models.secret_history import SecretRecord, SecretResponseStatus
from models.user import User, UserRole
from routes.dependencies import get_current_user
from services.analytics.audit_logging_service import AuditEventType
from services.infrastructure.project_service import ProjectService
from services.scanning.secrets.secret_history_service import SecretHistoryService
from services.scanning.secrets.secret_playbooks import DISCLAIMER, get_playbook
from services.scanning.secrets.secret_response_service import SecretResponseService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/secret-history", tags=["Secret History"])

project_service = ProjectService()
secret_history_service = SecretHistoryService()
response_service: SecretResponseService = secret_history_service.response_service


class SecretResponseUpdate(BaseModel):
    """Evidence supplied when a human records a secret decision."""

    status: SecretResponseStatus
    note: Optional[str] = Field(None, max_length=2000)
    reference: Optional[str] = Field(None, max_length=2048)
    owner: Optional[str] = Field(None, max_length=200)


async def _get_accessible_project(project_id: str, user: User) -> Project:
    """Return a project the user belongs to, hiding existence otherwise."""
    try:
        project = await Project.get(project_id)
    except Exception:
        project = None
    if project is None or not await project_service.user_has_access(
        project, str(user.id)
    ):
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def _can_respond(user: User, project: Project) -> bool:
    if project.owner_id == str(user.id):
        return True
    return user.role in (UserRole.ADMIN, UserRole.SECURITY_MANAGER)


async def _get_accessible_record(record_id: str, user: User):
    """Resolve the owning project of a record and enforce membership."""
    record = await secret_history_service.get_record(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Secret record not found")
    project = await secret_history_service.resolve_record_project(record)
    if project is None or not await project_service.user_has_access(
        project, str(user.id)
    ):
        raise HTTPException(status_code=404, detail="Secret record not found")
    return record, project


async def _audit_response(
    user: User,
    record: SecretRecord,
    project: Project,
    from_status: SecretResponseStatus,
    to_status: SecretResponseStatus,
    note_length: int,
    owner_set: bool,
    reference_set: bool,
) -> None:
    """Write one audit event without failing the user action or logging evidence."""
    try:
        from database import db_manager

        if db_manager.db is None:
            return

        from services.analytics.audit_logging_service import (
            AuditSeverity,
            get_audit_service,
        )

        await get_audit_service(db_manager.db).log_event(
            event_type=AuditEventType.SECRET_RESPONSE_UPDATED,
            user_id=str(user.id),
            resource_type="secret_record",
            resource_id=str(record.id),
            action=to_status.value,
            details={
                "project_id": str(project.id),
                "from_status": from_status.value,
                "to_status": to_status.value,
                "note_length": note_length,
                "owner_set": owner_set,
                "reference_set": reference_set,
            },
            severity=AuditSeverity.INFO,
        )
    except Exception as exc:  # pragma: no cover - defensive audit isolation
        logger.warning("Secret response audit event failed: %s", exc)


@router.get("")
async def list_secret_history(
    project_id: str = Query(..., description="Project ID"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    status: Optional[str] = Query(None, pattern="^(active|resolved|dismissed)$"),
    response_status: Optional[SecretResponseStatus] = Query(None),
    user: User = Depends(get_current_user),
):
    try:
        project = await _get_accessible_project(project_id, user)
        return await secret_history_service.get_secret_history(
            project=project,
            limit=limit,
            offset=offset,
            status=status,
            response_status=response_status,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to list secret history: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list secret history")


@router.get("/summary")
async def get_secret_summary(
    project_id: str = Query(..., description="Project ID"),
    user: User = Depends(get_current_user),
):
    try:
        project = await _get_accessible_project(project_id, user)
        return await secret_history_service.get_summary(project)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get secret summary: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get secret summary")


@router.get("/trends")
async def get_secret_trends(
    project_id: str = Query(..., description="Project ID"),
    limit: int = Query(30, ge=1, le=365),
    user: User = Depends(get_current_user),
):
    try:
        project = await _get_accessible_project(project_id, user)
        trends = await secret_history_service.get_trends(project, limit=limit)
        return {"trends": trends}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get secret trends: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get secret trends")


@router.get("/{record_id}")
async def get_secret_record(
    record_id: str,
    user: User = Depends(get_current_user),
):
    try:
        record, project = await _get_accessible_record(record_id, user)
        response = await response_service.get_for_record(str(record.id))
        serialized_response = (
            response_service.serialize(response, include_events=True)
            if response is not None
            else None
        )
        return {
            "record": secret_history_service.serialize_record(record, response),
            "response": serialized_response
            or response_service.default_payload(str(record.id)),
            "guidance": {
                **get_playbook(record.secret_type, record.rule_id),
                "disclaimer": DISCLAIMER,
            },
            "can_respond": _can_respond(user, project),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to get secret record: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load secret record")


@router.patch("/{record_id}/response")
async def update_secret_response(
    record_id: str,
    payload: SecretResponseUpdate,
    user: User = Depends(get_current_user),
):
    try:
        record, project = await _get_accessible_record(record_id, user)
        if not _can_respond(user, project):
            raise HTTPException(
                status_code=403,
                detail="Only admins, security managers, or the project owner can respond",
            )

        current = await response_service.get_for_record(str(record.id))
        from_status = (
            current.status if current else SecretResponseStatus.NEEDS_REVIEW
        )

        response = await response_service.record_response(
            record=record,
            project_id=str(project.id),
            actor=user,
            status=payload.status,
            note=payload.note,
            reference=payload.reference,
            owner=payload.owner,
        )

        await _audit_response(
            user=user,
            record=record,
            project=project,
            from_status=from_status,
            to_status=response.status,
            note_length=len(response.note or ""),
            owner_set=bool(response.owner),
            reference_set=bool(response.reference),
        )

        return {
            "response": response_service.serialize(response, include_events=True),
            "record": secret_history_service.serialize_record(record, response),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to update secret response: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to update secret response")
