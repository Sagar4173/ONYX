"""Per-user Jira connection and user-initiated issue creation routes."""

import asyncio
import logging
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from models.user import User
from routes.dependencies import get_current_user
from routes.reports.report_dependencies import get_accessible_scan_report
from services.analytics.audit_logging_service import AuditEventType
from services.integrations.jira_client import (
    JiraAuthError,
    JiraClient,
    JiraRequestError,
)
from services.integrations.jira_service import (
    JiraConnectionService,
    JiraIssueInProgressError,
    JiraIssueService,
    JiraValidationError,
    build_summary,
    normalise_issue_type,
    normalise_project_key,
    request_marker,
)
from services.integrations.jira_url import (
    JiraUrlError,
    ensure_public_jira_host,
    normalize_jira_site,
)
from utils.datetime_utils import ensure_utc
from utils.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/integrations/jira", tags=["Integrations"])


class JiraConnectionPayload(BaseModel):
    site_url: str = Field(..., max_length=2048)
    email: str = Field(..., max_length=320)
    api_token: Optional[str] = Field(None, max_length=4096)
    default_project_key: Optional[str] = Field(None, max_length=20)
    default_issue_type: str = Field("Task", max_length=50)


class JiraIssuePayload(BaseModel):
    scan_id: str = Field(..., min_length=1, max_length=200)
    finding_id: str = Field(..., min_length=1, max_length=200)
    project_key: Optional[str] = Field(None, max_length=20)
    issue_type: Optional[str] = Field(None, max_length=50)
    summary: Optional[str] = Field(None, max_length=2000)
    description: Optional[str] = Field(None, max_length=30_000)


def _connection_service() -> JiraConnectionService:
    return JiraConnectionService()


def _issue_service() -> JiraIssueService:
    return JiraIssueService()


async def _audit(
    event_type: AuditEventType,
    user_id: str,
    resource_type: str,
    resource_id: Optional[str],
    action: str,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """Write one audit event without failing the user action."""
    try:
        from database import db_manager

        if db_manager.db is None:
            return

        from services.analytics.audit_logging_service import (
            AuditSeverity,
            get_audit_service,
        )

        service = get_audit_service(db_manager.db)
        await service.log_event(
            event_type=event_type,
            user_id=user_id,
            resource_type=resource_type,
            resource_id=resource_id,
            action=action,
            details=details or {},
            severity=AuditSeverity.INFO,
        )
    except Exception as exc:  # pragma: no cover - defensive audit isolation
        logger.warning("Jira audit event failed: %s", exc)


def _link_to_response(link) -> Dict[str, Any]:
    created_at = getattr(link, "created_at", None)
    return {
        "issue_key": link.issue_key,
        "issue_url": link.issue_url,
        "project_key": link.project_key,
        "created_at": ensure_utc(created_at).isoformat() if created_at else None,
    }


def _raise_url_error(exc: Exception) -> None:
    raise HTTPException(status_code=422, detail=str(exc))


def _jira_http_status(exc: JiraRequestError) -> int:
    """Preserve safe Jira 4xx errors instead of reporting every failure as 502."""
    if exc.status_code == 429:
        return 429
    if exc.status_code in (400, 404, 422):
        return exc.status_code
    if exc.status_code is not None and 400 <= exc.status_code < 500:
        return 400
    return 502


def _may_have_created(exc: JiraRequestError) -> bool:
    """Return True when Jira may have created the issue despite the error."""
    if not exc.request_sent:
        return False
    if exc.status_code is not None and 400 <= exc.status_code < 500:
        return False
    return True


async def _record_failed(service: JiraConnectionService, connection) -> None:
    try:
        await service.record_verification(connection, "failed")
    except Exception as exc:  # pragma: no cover - verification is best effort
        logger.warning("Could not record Jira verification failure: %s", exc)


async def _abandon(service: JiraIssueService, link) -> None:
    try:
        await service.abandon_issue(link)
    except Exception as exc:  # pragma: no cover - reservation cleanup is best effort
        logger.warning("Could not release Jira issue reservation: %s", exc)


async def _validate_site_is_public(site_url: str) -> None:
    """Resolve the site with a bounded wait so a slow resolver cannot hang PUT."""
    try:
        await asyncio.wait_for(
            asyncio.to_thread(ensure_public_jira_host, site_url),
            timeout=5.0,
        )
    except TimeoutError as exc:
        raise JiraUrlError("Jira site URL must resolve to a public address") from exc


@router.get("")
@limiter.limit("60/minute")
async def get_jira_connection(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    service = _connection_service()
    connection = await service.get_for_user(str(current_user.id))
    if connection is None:
        return JSONResponse(status_code=200, content={"connected": False})
    return JSONResponse(
        status_code=200,
        content=service.describe(connection),
    )


@router.put("")
@limiter.limit("10/minute")
async def save_jira_connection(
    request: Request,
    payload: JiraConnectionPayload,
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    service = _connection_service()
    try:
        site_url = normalize_jira_site(payload.site_url)
        await _validate_site_is_public(site_url)
        connection = await service.save_for_user(
            str(current_user.id),
            site_url,
            payload.email,
            payload.api_token,
            payload.default_project_key,
            payload.default_issue_type,
        )
    except JiraValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except JiraUrlError as exc:
        _raise_url_error(exc)

    await _audit(
        AuditEventType.INTEGRATION_CONFIGURED,
        str(current_user.id),
        "jira_connection",
        str(current_user.id),
        "jira.connection.saved",
        {"site_url": connection.site_url},
    )
    return JSONResponse(status_code=200, content=service.describe(connection))


@router.delete("")
@limiter.limit("10/minute")
async def delete_jira_connection(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> Response:
    user_id = str(current_user.id)
    deleted = await _connection_service().delete_for_user(user_id)
    deleted_links = await _issue_service().delete_links_for_user(user_id)
    if deleted:
        await _audit(
            AuditEventType.INTEGRATION_CONFIGURED,
            user_id,
            "jira_connection",
            user_id,
            "jira.connection.deleted",
            {"links_deleted": deleted_links},
        )
    return Response(status_code=204)


@router.post("/test")
@limiter.limit("10/minute")
async def test_jira_connection(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    user_id = str(current_user.id)
    service = _connection_service()
    connection = await service.get_for_user(user_id)
    if connection is None:
        raise HTTPException(status_code=409, detail="Jira is not connected")

    try:
        token = service.token(connection)
        client = JiraClient(connection.site_url, connection.email, token)
        identity = await client.test_connection()
    except JiraAuthError as exc:
        await _record_failed(service, connection)
        raise HTTPException(status_code=400, detail=str(exc))
    except JiraUrlError as exc:
        await _record_failed(service, connection)
        raise HTTPException(status_code=400, detail=str(exc))
    except JiraRequestError as exc:
        await _record_failed(service, connection)
        raise HTTPException(status_code=_jira_http_status(exc), detail=str(exc))
    except Exception:
        logger.exception("Jira connection test could not be prepared")
        await _record_failed(service, connection)
        raise HTTPException(
            status_code=400,
            detail="Stored Jira connection could not be used; reconnect Jira",
        )

    await service.record_verification(connection, "ok")
    return JSONResponse(
        status_code=200,
        content={
            "account_id": identity.account_id,
            "display_name": identity.display_name,
            "email": identity.email,
            "site_url": connection.site_url,
            "last_verified_at": (
                ensure_utc(connection.last_verified_at).isoformat()
                if connection.last_verified_at
                else None
            ),
            "last_verified_status": connection.last_verified_status,
        },
    )


@router.get("/issues")
@limiter.limit("60/minute")
async def list_jira_issues(
    request: Request,
    scan_id: str = Query(...),
    finding_id: str = Query(...),
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    user_id = str(current_user.id)
    report = await get_accessible_scan_report(scan_id, user_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Scan report not found")

    links = await _issue_service().list_links(
        user_id,
        scan_id,
        finding_id,
    )
    return JSONResponse(
        status_code=200,
        content={"issues": [_link_to_response(link) for link in links]},
    )


@router.post("/issues")
@limiter.limit("30/minute")
async def create_jira_issue(
    request: Request,
    payload: JiraIssuePayload,
    current_user: User = Depends(get_current_user),
) -> JSONResponse:
    user_id = str(current_user.id)
    report = await get_accessible_scan_report(payload.scan_id, user_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Scan report not found")

    issue_service = _issue_service()
    finding = issue_service.find_finding(report, payload.finding_id)
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found")

    connection_service = _connection_service()
    connection = await connection_service.get_for_user(user_id)
    if connection is None:
        raise HTTPException(status_code=409, detail="Jira is not connected")

    try:
        project_key = normalise_project_key(
            payload.project_key or connection.default_project_key
        )
        issue_type = normalise_issue_type(
            payload.issue_type or connection.default_issue_type
        )
    except JiraValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if not project_key:
        raise HTTPException(status_code=422, detail="A Jira project key is required")

    # Build everything that can fail before reserving the issue slot, so a
    # rendering error cannot leave a pending claim behind.
    summary = payload.summary or build_summary(finding)
    description = payload.description or issue_service.build_description(
        report, finding
    )
    marker = request_marker(user_id, payload.scan_id, payload.finding_id)

    try:
        link, claimed = await issue_service.begin_issue(
            user_id=user_id,
            scan_id=payload.scan_id,
            finding_id=payload.finding_id,
            project_key=project_key,
        )
    except JiraIssueInProgressError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    if not claimed:
        return JSONResponse(
            status_code=200,
            content={
                "issue_key": link.issue_key,
                "issue_url": link.issue_url,
                "created": False,
            },
        )

    try:
        token = connection_service.token(connection)
        client = JiraClient(connection.site_url, connection.email, token)
    except Exception:
        await _abandon(issue_service, link)
        logger.exception("Stored Jira connection could not be used")
        raise HTTPException(
            status_code=400,
            detail="Stored Jira connection could not be used; reconnect Jira",
        )

    # Reconcile before creating: a prior attempt may have created the issue but
    # lost its response or failed to persist the link.
    try:
        existing_issue = await client.find_issue_by_label(marker)
    except JiraAuthError as exc:
        await _abandon(issue_service, link)
        raise HTTPException(status_code=400, detail=str(exc))
    except JiraUrlError as exc:
        await _abandon(issue_service, link)
        raise HTTPException(status_code=400, detail=str(exc))
    except JiraRequestError as exc:
        await _abandon(issue_service, link)
        raise HTTPException(status_code=_jira_http_status(exc), detail=str(exc))
    except Exception:
        await _abandon(issue_service, link)
        logger.exception("Jira reconciliation lookup failed")
        raise HTTPException(
            status_code=502,
            detail="Jira request failed; no issue was created",
        )

    created = existing_issue is None
    if created:
        try:
            issue = await client.create_issue(
                project_key=project_key,
                issue_type=issue_type,
                summary=summary,
                description=description,
                labels=[marker],
            )
        except JiraAuthError as exc:
            await _abandon(issue_service, link)
            raise HTTPException(status_code=400, detail=str(exc))
        except JiraUrlError as exc:
            await _abandon(issue_service, link)
            raise HTTPException(status_code=400, detail=str(exc))
        except JiraRequestError as exc:
            if _may_have_created(exc):
                logger.warning(
                    "Jira issue creation outcome is unknown; keeping the reservation"
                )
            else:
                await _abandon(issue_service, link)
            raise HTTPException(status_code=_jira_http_status(exc), detail=str(exc))
        except asyncio.CancelledError:
            logger.info("Jira issue creation cancelled; reservation expires by TTL")
            raise
        except Exception:
            logger.exception(
                "Jira issue creation failed after the request may have been sent"
            )
            raise HTTPException(
                status_code=502,
                detail="Jira request failed; verify Jira before retrying",
            )
    else:
        issue = existing_issue

    try:
        link = await issue_service.finish_issue(
            link,
            issue_key=issue.key,
            issue_url=issue.url,
        )
    except Exception:
        logger.exception("Jira issue created but its link could not be saved")
        raise HTTPException(
            status_code=502,
            detail=(
                "Jira has the issue but ONYX could not save the link; "
                "retry in a few minutes to link it"
            ),
        )
    if link is None:
        raise HTTPException(
            status_code=502,
            detail=(
                "Jira has the issue but ONYX could not save the link; "
                "retry in a few minutes to link it"
            ),
        )

    await _audit(
        AuditEventType.INTEGRATION_USED,
        user_id,
        "scan_report",
        payload.scan_id,
        "jira.issue.created" if created else "jira.issue.linked",
        {
            "finding_id": payload.finding_id,
            "issue_key": link.issue_key,
            "project_key": link.project_key,
        },
    )
    return JSONResponse(
        status_code=200,
        content={
            "issue_key": link.issue_key,
            "issue_url": link.issue_url,
            "created": created,
        },
    )
