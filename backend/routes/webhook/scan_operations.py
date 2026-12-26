import asyncio
import inspect
import logging
import re
import traceback
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from config import settings
from models.project import Project
from models.report import (
    GitMetadata,
    ScannerType,
    ScanReport,
    ScanResult,
    ScanStatus,
    SeverityLevel,
    VulnerabilityFinding,
)
from models.user import User
from routes.dependencies import get_current_user
from routes.webhook.processor import add_scan_log, get_scan_log
from routes.webhook.schemas import ScanRequest
from services.ai.enrichment import enrich_detailed_findings
from services.ai.post_scan import schedule_post_scan_ai
from services.gate.service import normalize_repository_url
from services.infrastructure.project_service import ProjectService
from services.infrastructure.repository_credentials import (
    RepositoryCredentialError,
    resolve_project_read_credential,
)
from services.notifications.websocket_manager import ws_manager
from services.scanning.cancellation import (
    clear_scan_cancelled,
    is_scan_cancelled,
    mark_scan_cancelled,
)
from services.scanning.progress import (
    ScanProgressTracker,
    build_scan_state,
    clamp_progress,
)
from services.scanning.scanners import get_security_scanner
from services.scanning.secrets.secret_history_service import SecretHistoryService
from services.scanning.storage import prepare_scan_results_for_storage
from services.service_registry import ServiceRegistry
from utils.error_handling import get_safe_error_detail
from utils.log_sanitization import sanitize_log_value
from utils.rate_limit import limiter
from utils.scan_scoring import (
    calculate_compliance_score,
    calculate_security_score,
    calculate_stage_coverage,
)
from utils.scan_selection import (
    REPOSITORY_SCAN_TYPES,
    ScanMode,
    resolve_repository_scan_types,
)
from utils.scrub import scrub_text
from utils.url_redaction import strip_url_credentials

logger = logging.getLogger(__name__)

project_service = ProjectService()

_SCAN_STAGE_PROGRESS = {
    "sast": (
        "Running SAST (Static Application Security Testing)...",
        "SAST Analysis",
    ),
    "secrets": (
        "Scanning for exposed secrets and credentials...",
        "Secrets Detection",
    ),
    "dependency": (
        "Analyzing dependencies for known vulnerabilities...",
        "Dependency Analysis",
    ),
    "container": (
        "Scanning container and filesystem artifacts...",
        "Container Analysis",
    ),
    "iac": (
        "Checking infrastructure and host configuration...",
        "IaC Analysis",
    ),
    "dast": (
        "Running dynamic application security testing...",
        "DAST Analysis",
    ),
}


def _scan_stage_progress(scan_types):
    """Return progress updates only for the stages that will execute."""
    _, selected, _ = resolve_repository_scan_types(scan_types)
    if not selected:
        selected = list(REPOSITORY_SCAN_TYPES)
    return [
        (20 + index * 15, *_SCAN_STAGE_PROGRESS[stage])
        for index, stage in enumerate(selected)
    ]

_SCANNER_TYPE_BY_NAME = {
    "bandit": ScannerType.SEMGREP,
    "bandit-sast": ScannerType.SEMGREP,
    "semgrep": ScannerType.SEMGREP,
    "codeql": ScannerType.CODEQL,
    "safety": ScannerType.SAFETY,
    "safety-sca": ScannerType.SAFETY,
    "npm-audit": ScannerType.SAFETY,
    "detect-secrets": ScannerType.GITLEAKS,
    "gitleaks": ScannerType.GITLEAKS,
    "sops": ScannerType.SOPS,
    "trivy": ScannerType.TRIVY,
    "checkov": ScannerType.CHECKOV,
    "dependency-governance": ScannerType.DEPENDENCY_GOVERNANCE,
    "dependency_governance": ScannerType.DEPENDENCY_GOVERNANCE,
    "ai-app": ScannerType.AI_APP,
    "ai_app": ScannerType.AI_APP,
    "lynis": ScannerType.LYNIS,
    "nuclei": ScannerType.NUCLEI,
    "zap": ScannerType.OWASP_ZAP,
    "owasp-zap": ScannerType.OWASP_ZAP,
    "owasp_zap": ScannerType.OWASP_ZAP,
}


def _scanner_type_for_name(name: str) -> ScannerType:
    """Map a raw scanner label to its report enum, preserving the default."""
    return _SCANNER_TYPE_BY_NAME.get(
        str(name).strip().lower(), ScannerType.GITLEAKS
    )

active_scans: Dict[str, bool] = {}

router = APIRouter()


def calculate_scan_duration(started_at: datetime, completed_at: datetime) -> int:
    """Return the observed scan duration in whole seconds."""
    return max(0, int((completed_at - started_at).total_seconds()))


async def _scan_with_timeout(
    scanner,
    repository_url: str,
    branch: str,
    timeout_seconds: Optional[float],
    **scan_kwargs,
):
    """Run the repository scanner under an optional overall deadline."""
    if timeout_seconds is None:
        return await scanner.scan_repository(
            repository_url=repository_url, branch=branch, **scan_kwargs
        )
    try:
        return await asyncio.wait_for(
            scanner.scan_repository(
                repository_url=repository_url, branch=branch, **scan_kwargs
            ),
            timeout=timeout_seconds,
        )
    except asyncio.TimeoutError as exc:
        if timeout_seconds >= 60:
            label = f"{timeout_seconds / 60:g} minute(s)"
        else:
            label = f"{timeout_seconds:g} second(s)"
        raise RuntimeError(f"Scan timed out after {label}") from exc


async def _scan_live_with_timeout(
    scanner,
    target_url: str,
    timeout_seconds: Optional[float],
    **scan_kwargs,
):
    """Run an authorized live application scan under an optional deadline."""
    if timeout_seconds is None:
        return await scanner.scan_live(target_url=target_url, **scan_kwargs)
    try:
        return await asyncio.wait_for(
            scanner.scan_live(target_url=target_url, **scan_kwargs),
            timeout=timeout_seconds,
        )
    except asyncio.TimeoutError as exc:
        if timeout_seconds >= 60:
            label = f"{timeout_seconds / 60:g} minute(s)"
        else:
            label = f"{timeout_seconds:g} second(s)"
        raise RuntimeError(f"Scan timed out after {label}") from exc


async def _project_scan_timeout(project_id: Optional[str]) -> Optional[int]:
    """Return a project's configured scan timeout in seconds."""
    if not project_id:
        return None
    try:
        project = await Project.get(project_id)
    except Exception as exc:
        logger.warning(
            "Could not load scan timeout for project %s: %s",
            sanitize_log_value(project_id),
            type(exc).__name__,
        )
        return None
    if not project:
        return None
    return project.scan_config.scan_timeout_minutes * 60


_SCAN_CREDENTIAL_ERROR = "GitHub reconnection or project token required"


async def _verify_scan_project_access(
    project_id: Optional[str], user_id: str
) -> Optional[Project]:
    """Require project visibility and scan permission for project scans."""
    if not project_id:
        return None
    project = await project_service.get_project_by_id(project_id, user_id)
    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found",
        )
    if not await project_service.user_has_permission(
        project, user_id, "scan"
    ):
        raise HTTPException(
            status_code=403,
            detail="You don't have permission to scan this project",
        )
    return project


def _scan_url_matches_project(project: Project, requested_url: str) -> bool:
    repo = getattr(project, "repository", None)
    stored_url = (getattr(repo, "url", "") or "").strip()
    if not stored_url or not requested_url:
        return False
    try:
        return normalize_repository_url(stored_url) == normalize_repository_url(
            requested_url
        )
    except ValueError:
        return False


def _verify_scan_request_matches_project(
    project: Optional[Project], scan_request: ScanRequest
) -> None:
    """Keep project scans bound to the stored repository/target/mode."""
    if project is None:
        return
    project_mode = project.effective_scan_mode()
    if scan_request.scan_mode != project_mode:
        raise HTTPException(
            status_code=422,
            detail="Scan mode does not match this project's configuration.",
        )
    if project_mode == ScanMode.LIVE:
        if scan_request.repository_url is not None:
            raise HTTPException(
                status_code=422,
                detail="Live Application Scan does not use a repository.",
            )
    else:
        if scan_request.repository_url is None or not _scan_url_matches_project(
            project, str(scan_request.repository_url)
        ):
            raise HTTPException(
                status_code=422,
                detail="Scan repository does not match this project.",
            )
    if project_mode in (ScanMode.LIVE, ScanMode.FULL_ASSESSMENT):
        stored_target = (
            project.scan_config.dast_target_url or ""
        ).strip()
        requested_target = (scan_request.dast_target_url or "").strip()
        if not stored_target or requested_target != stored_target:
            raise HTTPException(
                status_code=422,
                detail="DAST target does not match this project.",
            )
        if (
            not project.scan_config.dast_authorized
            or not scan_request.dast_authorized
        ):
            raise HTTPException(
                status_code=403,
                detail=(
                    "DAST target authorization is not recorded for this "
                    "project. Update the project configuration to confirm "
                    "ownership or authorization."
                ),
            )
        if (
            scan_request.host_audit_enabled
            and not project.scan_config.host_audit_enabled
        ):
            raise HTTPException(
                status_code=422,
                detail="Host audit is not enabled for this project.",
            )


def _scan_display_name(
    scan_request: ScanRequest, project: Optional[Project] = None
) -> str:
    if project is not None and project.name:
        return project.name
    if scan_request.repository_url:
        name = (
            str(scan_request.repository_url)
            .split("/")[-1]
            .replace(".git", "")
        )
        if name:
            return name
    if scan_request.dast_target_url:
        host = urlparse(scan_request.dast_target_url).hostname
        if host:
            return host
    return "Unknown Project"


async def _resolve_scan_credential(
    scan_request: ScanRequest,
) -> Optional[str]:
    """Resolve a read credential for scanning without persisting it."""
    explicit_token = (scan_request.access_token or "").strip() or None
    if not scan_request.project_id:
        return explicit_token
    try:
        project = await Project.get(scan_request.project_id)
    except Exception as exc:
        logger.warning(
            "Could not load project %s for scan credential: %s",
            sanitize_log_value(scan_request.project_id),
            type(exc).__name__,
        )
        return explicit_token
    if not project:
        return explicit_token
    if project.repository is None or scan_request.repository_url is None:
        # Live projects have no repository to attach stored credentials to.
        return None if scan_request.project_id else explicit_token
    requested_url = str(scan_request.repository_url).strip()
    if not _scan_url_matches_project(project, requested_url):
        # Never forward a stored project credential to a different repository.
        return explicit_token
    try:
        resolved = await resolve_project_read_credential(
            project, explicit_token=explicit_token
        )
    except RepositoryCredentialError:
        raise RepositoryCredentialError(_SCAN_CREDENTIAL_ERROR) from None
    if resolved.issue or (
        resolved.source == "github_connection" and not resolved.token
    ):
        raise RepositoryCredentialError(_SCAN_CREDENTIAL_ERROR)
    return resolved.token


def _report_metadata(scan_report) -> Dict:
    metadata = getattr(scan_report, "metadata", None)
    return metadata if isinstance(metadata, dict) else {}


def _progress_update_fields(update) -> Dict[str, object]:
    """Fields persisted for every monotonic progress update."""
    return {
        "progress": update.progress,
        "current_scanner": update.current_scanner,
        "metadata.scan_state": update.scan_state,
    }


_SCAN_CANCEL_ERROR = "Scan cancelled by user"


def _cancellation_update_fields(now: datetime) -> Dict[str, object]:
    """Terminal cancellation fields; deliberately leaves progress untouched."""
    return {
        "status": ScanStatus.CANCELLED,
        "error_message": _SCAN_CANCEL_ERROR,
        "completed_at": now,
        "current_scanner": None,
        "updated_at": now,
        "metadata.scan_state.phase": "cancelled",
        "metadata.scan_state.message": _SCAN_CANCEL_ERROR,
        "metadata.scan_state.current_scanner": None,
        "metadata.scan_state.updated_at": now.isoformat(),
    }


async def _persist_cancelled(scan_id: str) -> None:
    """Make the cancellation terminal even if the stop route's write failed."""
    try:
        await ScanReport.find_one(ScanReport.scan_id == scan_id).update(
            {"$set": _cancellation_update_fields(datetime.now(timezone.utc))}
        )
    except Exception as exc:
        logger.warning(
            "Failed to persist cancellation for scan %s: %s",
            scan_id,
            type(exc).__name__,
        )


@router.get("/scan/{scan_id}/status")
async def get_scan_status(
    scan_id: str,
    current_user: User = Depends(get_current_user)
) -> JSONResponse:
    try:
        scan_report = await ScanReport.find_one(ScanReport.scan_id == scan_id)

        if not scan_report:
            raise HTTPException(status_code=404, detail="Scan not found")

        user_id = str(current_user.id)
        report_user_id = getattr(scan_report, 'user_id', None)

        if report_user_id and report_user_id != user_id:
            raise HTTPException(status_code=403, detail="Access denied to this scan")

        cancelled = await is_scan_cancelled(
            scan_id,
            local=scan_id in active_scans and not active_scans[scan_id],
        )
        report_metadata = _report_metadata(scan_report)
        status_value = (
            scan_report.status.value
            if hasattr(scan_report.status, 'value')
            else str(scan_report.status)
        )
        report_progress = clamp_progress(
            getattr(scan_report, 'progress', 0) or 0
        )
        error_message = getattr(scan_report, 'error_message', None)
        legacy_cancelled = (
            status_value == "failed"
            and error_message == _SCAN_CANCEL_ERROR
        )
        if status_value == "cancelled" or legacy_cancelled:
            cancelled = True
        state_status = (
            "cancelled"
            if cancelled and status_value in ("failed", "cancelled")
            else status_value
        )
        scan_state = build_scan_state(
            report_metadata.get("scan_state"),
            progress=report_progress,
            status=state_status,
            current_scanner=getattr(scan_report, 'current_scanner', None),
            message=error_message if status_value in ("failed", "cancelled") else None,
            tools_used=report_metadata.get("tools_used", []),
            failed_tools=report_metadata.get("failed_tools", []),
            selected_scanners=report_metadata.get("selected_scanners", []),
        )

        return JSONResponse(
            status_code=200,
            content={
                "id": str(scan_report.id),
                "scan_id": scan_id,
                "status": status_value,
                "project_name": scan_report.project_name,
                "total_findings": scan_report.total_findings,
                "findings_by_severity": scan_report.findings_by_severity,
                "created_at": scan_report.created_at.isoformat() if scan_report.created_at else None,
                "started_at": scan_report.started_at.isoformat() if hasattr(scan_report, 'started_at') and scan_report.started_at else None,
                "completed_at": scan_report.completed_at.isoformat() if scan_report.completed_at else None,
                "progress": scan_state["progress"],
                "current_scanner": scan_state["current_scanner"],
                "error_message": error_message,
                "is_cancelled": cancelled,
                "scan_state": scan_state,
                "log": get_scan_log(scan_id),
                "scan_types": report_metadata.get("scan_types", []),
                "tools_used": report_metadata.get("tools_used", []),
                "failed_tools": report_metadata.get("failed_tools", []),
                "failed_stages": report_metadata.get("failed_stages", []),
                "partial_scan": report_metadata.get("partial_scan", False),
                "stage_coverage": report_metadata.get("stage_coverage", {}),
                "scan_mode": report_metadata.get("scan_mode"),
                "scan_target_url": report_metadata.get("scan_target_url"),
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get scan status: {str(e)}")
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e, "Failed to get scan status"))


@router.post("/scan/{scan_id}/stop")
async def stop_scan(
    scan_id: str,
    current_user: User = Depends(get_current_user)
) -> JSONResponse:
    try:
        scan_report = await ScanReport.find_one(ScanReport.scan_id == scan_id)

        if not scan_report:
            raise HTTPException(status_code=404, detail="Scan not found")

        user_id = str(current_user.id)
        report_user_id = getattr(scan_report, 'user_id', None)

        if report_user_id and report_user_id != user_id:
            raise HTTPException(status_code=403, detail="Access denied to this scan")

        if scan_report.status not in [ScanStatus.PENDING, ScanStatus.RUNNING]:
            return JSONResponse(
                status_code=200,
                content={
                    "message": "Scan is already completed or failed",
                    "scan_id": scan_id,
                    "status": scan_report.status.value if hasattr(scan_report.status, 'value') else str(scan_report.status)
                }
            )

        active_scans[scan_id] = False
        await mark_scan_cancelled(scan_id)

        now = datetime.now(timezone.utc)
        await ScanReport.find_one(ScanReport.scan_id == scan_id).update({
            "$set": _cancellation_update_fields(now)
        })

        logger.info(f"Scan {sanitize_log_value(scan_id)} cancelled by user")

        metadata = _report_metadata(scan_report)
        cancel_progress = clamp_progress(
            getattr(scan_report, "progress", 0) or 0
        )
        cancel_state = build_scan_state(
            metadata.get("scan_state"),
            progress=cancel_progress,
            status="cancelled",
            message=_SCAN_CANCEL_ERROR,
            tools_used=metadata.get("tools_used", []),
            failed_tools=metadata.get("failed_tools", []),
            selected_scanners=metadata.get("selected_scanners", []),
        )
        project_name = getattr(scan_report, "project_name", None)
        report_user_id = getattr(scan_report, "user_id", None)
        try:
            await ws_manager.notify_scan_cancelled(
                scan_id,
                project_name if isinstance(project_name, str) and project_name else "Project",
                user_id=report_user_id if isinstance(report_user_id, str) else None,
                progress=cancel_state["progress"],
                scan_state=cancel_state,
            )
        except Exception as notify_error:
            logger.debug(
                "Failed to broadcast scan cancellation for %s: %s",
                sanitize_log_value(scan_id),
                type(notify_error).__name__,
            )

        return JSONResponse(
            status_code=200,
            content={
                "message": "Scan cancelled successfully",
                "scan_id": scan_id,
                "status": "cancelled",
                "progress": cancel_state["progress"],
                "scan_state": cancel_state,
                "error_message": _SCAN_CANCEL_ERROR,
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to stop scan: {str(e)}")
        raise HTTPException(status_code=500, detail=get_safe_error_detail(e, "Failed to stop scan"))


@router.post("/scan")
@limiter.limit("10/minute")
async def submit_scan(
    request: Request,
    scan_request: ScanRequest,
    current_user: User = Depends(get_current_user)
) -> JSONResponse:
    try:
        scan_id = str(uuid.uuid4())
        user_id = str(current_user.id)

        project = await _verify_scan_project_access(
            scan_request.project_id, user_id
        )
        _verify_scan_request_matches_project(project, scan_request)

        project_name = _scan_display_name(scan_request, project)

        logger.info(
            f"Manual scan submitted by user {sanitize_log_value(current_user.username)} "
            f"for {sanitize_log_value(project_name)} (ID: {sanitize_log_value(scan_id)})"
        )

        try:
            repository_url = (
                str(scan_request.repository_url)
                if scan_request.repository_url
                else ""
            )
            branch = scan_request.branch if repository_url else ""
            git_metadata = GitMetadata(
                repository_url=repository_url,
                branch=branch,
                commit_hash="pending",
                commit_message="Manual scan initiated",
                commit_author="Manual Scan",
                commit_timestamp=datetime.now(timezone.utc),
                pr_number=None,
                event_type="manual_scan"
            )

            tags = [project_name.lower().replace('-', '_')]
            tags.append(
                branch.replace('/', '_')
                if repository_url
                else scan_request.scan_mode.value
            )
            report_metadata = {
                "scan_types": scan_request.scan_types,
                "scan_mode": scan_request.scan_mode.value,
                "initiated_by": current_user.username,
                "initiated_by_user_id": user_id,
                "source": "webhook_api",
                "host_audit_enabled": bool(scan_request.host_audit_enabled),
            }
            if scan_request.dast_target_url:
                report_metadata["scan_target_url"] = scan_request.dast_target_url
                report_metadata["dast_authorized"] = bool(
                    scan_request.dast_authorized
                )
            scan_report = ScanReport(
                scan_id=scan_id,
                project_name=project_name,
                project_id=scan_request.project_id,
                user_id=user_id,
                status=ScanStatus.PENDING,
                created_at=datetime.now(timezone.utc),
                git_metadata=git_metadata,
                scan_results=[],
                total_findings=0,
                findings_by_severity={
                    "critical": 0,
                    "high": 0,
                    "medium": 0,
                    "low": 0,
                    "info": 0
                },
                tags=tags,
                metadata=report_metadata
            )

            await scan_report.insert()

            timeout_seconds = await _project_scan_timeout(
                scan_request.project_id
            )
            asyncio.create_task(
                process_real_scan(
                    scan_id,
                    scan_request,
                    git_metadata,
                    timeout_seconds=timeout_seconds,
                )
            )

        except Exception as creation_error:
            logger.error(
                "Error creating scan report: %s",
                scrub_text(str(creation_error), limit=500),
            )
            logger.error(
                "Full creation error: %s",
                scrub_text(traceback.format_exc(), limit=4000),
            )
            raise creation_error

        _, selected_stage_types, _ = resolve_repository_scan_types(
            scan_request.scan_types
        )
        return JSONResponse(
            status_code=202,
            content={
                "message": "Scan submitted successfully",
                "scan_id": scan_id,
                "status": "pending",
                "project_name": project_name,
                "scan_mode": scan_request.scan_mode.value,
                "repository_url": (
                    strip_url_credentials(str(scan_request.repository_url))
                    if scan_request.repository_url
                    else None
                ),
                "branch": scan_request.branch if scan_request.repository_url else None,
                "dast_target_url": scan_request.dast_target_url,
                "scan_types": selected_stage_types or scan_request.scan_types,
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(
            "Failed to submit scan: %s", scrub_text(str(e), limit=500)
        )
        logger.error(
            "Full scan submission error: %s",
            scrub_text(traceback.format_exc(), limit=4000),
        )
        raise HTTPException(
            status_code=500,
            detail=get_safe_error_detail(e, "Failed to submit scan")
        )


def _finding_metadata(finding_data: dict) -> dict:
    """Preserve fields the API, auto-fix, code viewer, and secret history need."""
    metadata = {}
    for key in (
        "package_name",
        "vulnerable_spec",
        "cve_id",
        "hashed_secret",
        "secret_type",
        "is_secret",
        "is_verified",
    ):
        value = finding_data.get(key)
        if value is not None and value != "":
            metadata[key] = value
    code_context = finding_data.get("code_context")
    if isinstance(code_context, dict) and code_context.get("lines"):
        metadata["code_context"] = code_context
    return metadata


def _terminal_scan_status(scan_metadata: Optional[Dict]) -> ScanStatus:
    """Map per-tool scanner failures to the terminal report status."""
    metadata = scan_metadata or {}
    failed_stages = list(metadata.get("failed_stages") or [])
    failed_tools = list(metadata.get("failed_tools") or [])
    if not failed_stages and not failed_tools:
        return ScanStatus.COMPLETED
    if "tools_used" in metadata and not (metadata.get("tools_used") or []):
        return ScanStatus.FAILED
    return ScanStatus.PARTIAL


async def process_real_scan(
    scan_id: str,
    scan_request: ScanRequest,
    git_metadata: GitMetadata,
    timeout_seconds: Optional[float] = None,
) -> str:
    project_name = "Unknown Project"
    scan_user_id = None
    scan_report = None
    tracker: Optional[ScanProgressTracker] = None

    try:
        project_for_scan = None
        if scan_request.project_id:
            try:
                project_for_scan = await Project.get(scan_request.project_id)
            except Exception:
                project_for_scan = None
        project_name = _scan_display_name(scan_request, project_for_scan)
        # A stop request may arrive before this task starts. Preserve that
        # cancellation instead of overwriting it with a fresh RUNNING state.
        active_scans.setdefault(scan_id, True)
        scan_started_at = datetime.now(timezone.utc)

        scan_report = await ScanReport.find_one(ScanReport.scan_id == scan_id)
        scan_user_id = getattr(scan_report, "user_id", None) if scan_report else None

        if await is_scan_cancelled(
            scan_id, local=not active_scans.get(scan_id, True)
        ):
            logger.info(f"Scan {scan_id} was cancelled before starting")
            await _persist_cancelled(scan_id)
            return "cancelled"

        tracker = ScanProgressTracker(
            progress=5,
            phase="initializing",
            message="Initializing security scan environment...",
            current_scanner="Initializing security scan environment...",
        )
        start_state = tracker.snapshot()
        await ScanReport.find_one(ScanReport.scan_id == scan_id).update(
            {"$set": {
                "status": ScanStatus.RUNNING,
                "started_at": scan_started_at,
                "progress": start_state["progress"],
                "current_scanner": start_state["current_scanner"],
                "metadata.scan_state": start_state,
            }}
        )

        await ws_manager.notify_scan_started(
            scan_id,
            project_name,
            user_id=scan_user_id,
            progress=start_state["progress"],
            scan_state=start_state,
        )
        add_scan_log(scan_id, "INFO", f"Security scan started for {project_name}")

        logger.info(f"Starting real security scan for {scan_id}")

        if await is_scan_cancelled(
            scan_id, local=not active_scans.get(scan_id, True)
        ):
            logger.info(f"Scan {scan_id} was cancelled before starting")
            await _persist_cancelled(scan_id)
            return "cancelled"

        if scan_request.scan_mode == ScanMode.LIVE:
            clone_update = tracker.set_checkpoint(
                10,
                "initializing",
                "Preparing authorized live application scan...",
                current_scanner="Preparing live target",
            )
            checkpoint_log = "Preparing authorized live application scan"
        else:
            clone_update = tracker.set_checkpoint(
                10,
                "cloning",
                "Cloning repository and preparing codebase...",
                current_scanner="Cloning repository",
            )
            checkpoint_log = "Cloning repository"
        await ScanReport.find_one(ScanReport.scan_id == scan_id).update(
            {"$set": _progress_update_fields(clone_update)}
        )
        await ws_manager.notify_scan_progress(
            scan_id,
            project_name,
            clone_update.progress,
            clone_update.current_scanner or "Preparing scan",
            user_id=scan_user_id,
            scan_state=clone_update.scan_state,
        )
        add_scan_log(scan_id, "SCAN", checkpoint_log)

        scanner = get_security_scanner()

        if await is_scan_cancelled(
            scan_id, local=not active_scans.get(scan_id, True)
        ):
            logger.info(f"Scan {scan_id} was cancelled")
            await _persist_cancelled(scan_id)
            return "cancelled"

        resolved_token = (
            None
            if scan_request.scan_mode == ScanMode.LIVE
            or scan_request.repository_url is None
            else await _resolve_scan_credential(scan_request)
        )

        _, upstream_selected, _ = resolve_repository_scan_types(
            scan_request.scan_types
        )
        requested_labels = upstream_selected or list(REPOSITORY_SCAN_TYPES)
        add_scan_log(
            scan_id,
            "INFO",
            f"Scan stages: {', '.join(requested_labels)}",
        )

        progress_lock = asyncio.Lock()

        async def forward_progress(event: Dict) -> None:
            """Persist scanner progress events, console logs, and websocket updates."""
            if not isinstance(event, dict) or tracker is None:
                return
            if await is_scan_cancelled(
                scan_id, local=not active_scans.get(scan_id, True)
            ):
                return
            safe_event = dict(event)
            for key, limit in (
                ("message", 500),
                ("error", 300),
                ("current_scanner", 120),
            ):
                if safe_event.get(key) is not None:
                    safe_event[key] = scrub_text(
                        str(safe_event.get(key) or "").strip(), limit=limit
                    )
            scanners = safe_event.get("scanners")
            if isinstance(scanners, list):
                safe_scanners = []
                for item in scanners[:64]:
                    if not isinstance(item, dict):
                        continue
                    safe_item = dict(item)
                    for key, limit in (("message", 300), ("error", 300)):
                        if safe_item.get(key) is not None:
                            safe_item[key] = scrub_text(
                                str(safe_item.get(key) or "").strip(), limit=limit
                            )
                    safe_scanners.append(safe_item)
                safe_event["scanners"] = safe_scanners

            async with progress_lock:
                update = tracker.apply_event(safe_event)
                if not update.changed:
                    return
                await ScanReport.find_one(ScanReport.scan_id == scan_id).update(
                    {"$set": _progress_update_fields(update)}
                )
                if update.message:
                    add_scan_log(scan_id, update.level or "SCAN", update.message)
                await ws_manager.notify_scan_progress(
                    scan_id,
                    project_name,
                    update.progress,
                    update.current_scanner or update.message or "Scanning",
                    user_id=scan_user_id,
                    scan_state=update.scan_state,
                )

        scan_kwargs = {"scan_types": list(scan_request.scan_types or [])}
        if resolved_token:
            scan_kwargs["access_token"] = resolved_token
        is_live_scan = scan_request.scan_mode == ScanMode.LIVE
        if scan_request.dast_target_url and not is_live_scan:
            scan_kwargs["dast_target_url"] = scan_request.dast_target_url
        if scan_request.dast_authorized:
            scan_kwargs["dast_authorized"] = True
        if scan_request.host_audit_enabled and not is_live_scan:
            scan_kwargs["host_audit_enabled"] = True

        scan_entrypoint = (
            scanner.scan_live if is_live_scan else scanner.scan_repository
        )
        try:
            scanner_params = inspect.signature(scan_entrypoint).parameters
            accepts_progress = "progress_callback" in scanner_params or any(
                param.kind == inspect.Parameter.VAR_KEYWORD
                for param in scanner_params.values()
            )
        except (TypeError, ValueError):
            accepts_progress = True
        if accepts_progress:
            scan_kwargs["progress_callback"] = forward_progress
        if is_live_scan:
            if not scan_request.dast_target_url:
                raise ValueError(
                    "DAST target URL is required for Live Application Scan."
                )
            scan_results = await _scan_live_with_timeout(
                scanner,
                scan_request.dast_target_url,
                timeout_seconds,
                **scan_kwargs,
            )
        else:
            if scan_request.repository_url is None:
                raise ValueError(
                    "Repository URL is required for Repository Scans."
                )
            scan_results = await _scan_with_timeout(
                scanner,
                str(scan_request.repository_url),
                scan_request.branch,
                timeout_seconds,
                **scan_kwargs,
            )

        if await is_scan_cancelled(
            scan_id, local=not active_scans.get(scan_id, True)
        ):
            logger.info(f"Scan {scan_id} was cancelled after scan")
            await _persist_cancelled(scan_id)
            return "cancelled"

        processing_update = tracker.set_checkpoint(
            70,
            "processing",
            "Processing and categorizing findings...",
            current_scanner="Processing Results",
        )
        async with progress_lock:
            await ScanReport.find_one(ScanReport.scan_id == scan_id).update(
                {"$set": _progress_update_fields(processing_update)}
            )
            await ws_manager.notify_scan_progress(
                scan_id,
                project_name,
                processing_update.progress,
                processing_update.current_scanner or "Processing Results",
                user_id=scan_user_id,
                scan_state=processing_update.scan_state,
            )
        add_scan_log(scan_id, "SCAN", "Processing Results")

        total_findings = scan_results['total_findings']
        findings_by_severity = scan_results['findings_by_severity']
        detailed_findings = scan_results['detailed_findings']
        repo_metadata = scan_results['repository_metadata']
        scan_metadata = scan_results['scan_metadata']
        terminal_status = _terminal_scan_status(scan_metadata)
        tracker.reconcile_result(scan_metadata)
        security_score = calculate_security_score(findings_by_severity)
        compliance_score = calculate_compliance_score(findings_by_severity)
        stage_coverage = scan_metadata.get('stage_coverage')
        if not isinstance(stage_coverage, dict):
            selected_for_coverage = (
                scan_metadata.get('scan_types')
                or list(scan_request.scan_types or [])
            )
            tools_used_value = (
                scan_metadata.get('tools_used')
                if 'tools_used' in scan_metadata
                else None
            )
            stage_coverage = calculate_stage_coverage(
                selected_for_coverage,
                tools_used_value,
                scan_metadata.get('failed_tools'),
            )
        add_scan_log(
            scan_id,
            "SCAN",
            f"Processed {total_findings} finding(s); security score {round(security_score)}",
        )

        if repo_metadata:
            git_metadata.commit_hash = repo_metadata.get('commit_hash', git_metadata.commit_hash)
            git_metadata.commit_message = repo_metadata.get('commit_message', git_metadata.commit_message)
            git_metadata.commit_author = repo_metadata.get('commit_author', git_metadata.commit_author)

        completed_at = datetime.now(timezone.utc)
        scan_duration = calculate_scan_duration(scan_started_at, completed_at)

        scan_results_list = []

        findings_by_scanner = {}
        for finding in detailed_findings:
            scanner = finding.get('scanner', 'detect-secrets')
            if scanner not in findings_by_scanner:
                findings_by_scanner[scanner] = []
            findings_by_scanner[scanner].append(finding)

        for scanner_name, scanner_findings in findings_by_scanner.items():
            scanner_type = _scanner_type_for_name(scanner_name)
            add_scan_log(
                scan_id,
                "INFO",
                f"{scanner_name}: {len(scanner_findings)} finding(s)",
            )

            finding_objects = []
            for finding_data in scanner_findings:
                severity_str = finding_data.get('severity', 'medium').lower()
                severity = SeverityLevel.MEDIUM
                if severity_str == 'critical':
                    severity = SeverityLevel.CRITICAL
                elif severity_str == 'high':
                    severity = SeverityLevel.HIGH
                elif severity_str == 'medium':
                    severity = SeverityLevel.MEDIUM
                elif severity_str == 'low':
                    severity = SeverityLevel.LOW
                elif severity_str == 'info':
                    severity = SeverityLevel.INFO

                confidence_str = finding_data.get('confidence', 'medium').upper()

                finding_obj = VulnerabilityFinding(
                    id=finding_data.get('rule_id', f"{scanner_name}_{len(finding_objects)}"),
                    scanner=scanner_type,
                    rule_id=finding_data.get('rule_id', f"{scanner_name}_{len(finding_objects)}"),
                    title=finding_data.get('title', 'Security Finding'),
                    description=finding_data.get('description', ''),
                    severity=severity,
                    confidence=confidence_str,
                    file_path=finding_data.get('file_path', ''),
                    line_start=finding_data.get('line_number'),
                    line_end=finding_data.get('line_number'),
                    column_start=finding_data.get('column_number'),
                    column_end=finding_data.get('column_number'),
                    code_snippet=finding_data.get('code_snippet', ''),
                    owasp_category=finding_data.get('owasp_category', 'Security'),
                    references=[],
                    metadata=_finding_metadata(finding_data)
                )
                finding_objects.append(finding_obj)

            scan_result = ScanResult(
                scanner=scanner_type,
                status=ScanStatus.COMPLETED,
                started_at=completed_at - timedelta(seconds=scan_duration),
                completed_at=completed_at,
                duration_seconds=scan_duration,
                findings=finding_objects,
                error_message="",
                summary={
                    "critical": len([f for f in finding_objects if f.severity == SeverityLevel.CRITICAL]),
                    "high": len([f for f in finding_objects if f.severity == SeverityLevel.HIGH]),
                    "medium": len([f for f in finding_objects if f.severity == SeverityLevel.MEDIUM]),
                    "low": len([f for f in finding_objects if f.severity == SeverityLevel.LOW]),
                    "info": len([f for f in finding_objects if f.severity == SeverityLevel.INFO])
                }
            )
            scan_results_list.append(scan_result)

        save_update = tracker.set_checkpoint(
            80,
            "processing",
            "Saving scan results to database...",
            current_scanner="Saving scan results",
        )
        async with progress_lock:
            await ScanReport.find_one(ScanReport.scan_id == scan_id).update(
                {"$set": _progress_update_fields(save_update)}
            )
            await ws_manager.notify_scan_progress(
                scan_id,
                project_name,
                save_update.progress,
                save_update.current_scanner or "Saving scan results",
                user_id=scan_user_id,
                scan_state=save_update.scan_state,
            )
        add_scan_log(scan_id, "SCAN", "Saving scan results to database")

        stored_findings = prepare_scan_results_for_storage(scan_results_list)
        if stored_findings.truncated:
            add_scan_log(
                scan_id,
                "WARN",
                f"Stored {stored_findings.stored_findings} of "
                f"{stored_findings.total_findings} findings to keep the report "
                "within storage limits.",
            )

        finalizing_update = tracker.set_checkpoint(
            85,
            "processing",
            "Finalizing scan results...",
            current_scanner="Finalizing scan results",
        )
        # Keep each MongoDB write well under the 16 MiB BSON command limit:
        # findings go in their own bounded update, summaries in a small one.
        await ScanReport.find_one(ScanReport.scan_id == scan_id).update(
            {"$set": {"scan_results": stored_findings.scan_results}}
        )
        await ScanReport.find_one(ScanReport.scan_id == scan_id).update({
            "$set": {
                "duration_seconds": scan_duration,
                "total_findings": total_findings,
                "findings_by_severity": findings_by_severity,
                "git_metadata.commit_hash": git_metadata.commit_hash,
                "git_metadata.commit_message": git_metadata.commit_message,
                "git_metadata.commit_author": git_metadata.commit_author,
                "updated_at": datetime.now(timezone.utc),
                "progress": finalizing_update.progress,
                "current_scanner": finalizing_update.current_scanner,
                "metadata.scan_state": finalizing_update.scan_state,
                "metadata.findings": stored_findings.fix_metadata,
                "metadata.findings_truncated": stored_findings.truncated,
                "metadata.stored_findings": stored_findings.stored_findings,
                "metadata.scan_completed": True,
                "metadata.scan_types": scan_metadata.get(
                    'scan_types', scan_request.scan_types
                ),
                "metadata.requested_scan_types": scan_metadata.get(
                    'requested_scan_types', scan_request.scan_types
                ),
                "metadata.unsupported_scan_types": scan_metadata.get(
                    'unsupported_scan_types', []
                ),
                "metadata.failed_stages": scan_metadata.get('failed_stages', []),
                "metadata.failed_tools": scan_metadata.get('failed_tools', []),
                "metadata.partial_scan": terminal_status == ScanStatus.PARTIAL,
                "metadata.tools_used": scan_metadata.get('tools_used', []),
                "metadata.stage_coverage": stage_coverage,
                "metadata.security_score": security_score,
                "metadata.compliance_score": compliance_score,
                "metadata.scanned_files": scan_metadata.get('scanned_files', {}),
                "metadata.scan_mode": scan_request.scan_mode.value,
                "metadata.scan_target_url": scan_request.dast_target_url,
                "metadata.dast_authorized": bool(
                    scan_request.dast_authorized
                    and scan_request.scan_mode != ScanMode.REPOSITORY
                ),
                "metadata.real_scan": True
            }
        })

        compliance_result = None
        try:
            if scan_results_list and any(r.findings for r in scan_results_list):
                logger.info(f"Starting compliance analysis for scan {scan_id}")
                from services.compliance.compliance_analyzer import ComplianceAnalysisService
                compliance_service = ComplianceAnalysisService()

                report_for_compliance = await ScanReport.find_one(ScanReport.scan_id == scan_id)
                if report_for_compliance:
                    compliance_result = await compliance_service.analyze_scan_for_compliance(
                        report_for_compliance
                    )
                    if compliance_result:
                        logger.info(f"Compliance analysis completed for scan {scan_id}")
        except Exception as compliance_error:
            logger.warning(f"Compliance analysis failed for scan {scan_id}: {str(compliance_error)}")

        cve_enrichments = []
        try:
            if detailed_findings:
                logger.info(f"Starting CVE correlation for scan {scan_id}")
                threat_intel = ServiceRegistry.get_threat_intelligence()

                if not threat_intel:
                    logger.warning("Threat intelligence engine not available, skipping CVE enrichment")

                cve_ids_found = set()
                dependencies_found = set()

                for finding in detailed_findings:
                    cve_pattern = r'CVE-\d{4}-\d{4,7}'
                    cve_matches = re.findall(cve_pattern, finding.get('description', '') + ' ' + finding.get('title', ''))
                    cve_ids_found.update(cve_matches)

                    if finding.get('scanner') == 'safety':
                        package_name = finding.get('metadata', {}).get('package')
                        if package_name:
                            dependencies_found.add(package_name)

                enriched_count = 0
                for cve_id in cve_ids_found:
                    cve_data = await threat_intel.get_cve_data(cve_id) if threat_intel else None
                    if cve_data:
                        enrichment = {
                            "cve_id": cve_id,
                            "cvss_score": cve_data.cvss_score,
                            "severity": cve_data.severity.value,
                            "kev_listed": cve_data.kev_listed,
                            "exploit_available": cve_data.exploit_available,
                            "epss_score": cve_data.epss_score,
                            "description": cve_data.description,
                            "published_date": cve_data.published_date.isoformat(),
                            "reference_urls": cve_data.reference_urls[:3]
                        }
                        cve_enrichments.append(enrichment)
                        enriched_count += 1

                if enriched_count > 0:
                    logger.info(f"Enriched {enriched_count} findings with CVE threat intelligence")
                else:
                    logger.info("No CVE threat intelligence correlations found")

        except Exception as cve_error:
            logger.warning(f"CVE correlation failed for scan {scan_id}: {str(cve_error)}")

        enrichment_applied = False
        if detailed_findings and not settings.use_mock_scanners:
            enrichment_applied = await enrich_detailed_findings(detailed_findings)
            if enrichment_applied:
                logger.info(f"AI remediation enrichment applied for scan {scan_id}")

        if await is_scan_cancelled(
            scan_id, local=not active_scans.get(scan_id, True)
        ):
            logger.info(f"Scan {scan_id} was cancelled before completion")
            await _persist_cancelled(scan_id)
            return "cancelled"

        failure_message = "All requested scanners failed"
        if terminal_status == ScanStatus.FAILED:
            finish_update = tracker.finish("failed", message=failure_message)
        elif terminal_status == ScanStatus.PARTIAL:
            finish_update = tracker.finish(
                "partial", message=f"Scan partially completed for {project_name}"
            )
        else:
            finish_update = tracker.finish(
                "completed", message=f"Scan completed for {project_name}"
            )

        final_update = {
            "status": terminal_status,
            "completed_at": completed_at,
            "progress": finish_update.progress,
            "current_scanner": None,
            "metadata.scan_state": finish_update.scan_state,
            "updated_at": datetime.now(timezone.utc),
            "metadata.ai_status": (
                "skipped" if settings.use_mock_scanners else "queued"
            ),
        }
        if terminal_status == ScanStatus.FAILED:
            final_update["error_message"] = failure_message
        if compliance_result:
            final_update["compliance_analysis"] = compliance_result
        if cve_enrichments:
            final_update["cve_threat_intelligence"] = cve_enrichments
        if enrichment_applied:
            # Rebuild only the compact fix metadata instead of duplicating the
            # full findings payload into the report document.
            final_update["metadata.findings"] = stored_findings.fix_metadata

        await ScanReport.find_one(ScanReport.scan_id == scan_id).update({"$set": final_update})

        # A stop request may land between the pre-write check and this update.
        # Re-check and restore the cancelled state if that happened.
        if await is_scan_cancelled(
            scan_id, local=not active_scans.get(scan_id, True)
        ):
            await _persist_cancelled(scan_id)
            logger.info(f"Scan {scan_id} was cancelled before completion")
            return "cancelled"

        if terminal_status == ScanStatus.FAILED:
            if scan_id in active_scans:
                del active_scans[scan_id]
            await ws_manager.notify_scan_failed(
                scan_id,
                project_name,
                failure_message,
                user_id=scan_user_id,
                progress=finish_update.progress,
                scan_state=finish_update.scan_state,
            )
            add_scan_log(scan_id, "ERROR", f"Scan failed: {failure_message}")
            return "failed"

        if "secrets" in (scan_metadata.get("scan_types") or []):
            try:
                completed_report = await ScanReport.find_one(
                    ScanReport.scan_id == scan_id
                )
                if completed_report is not None:
                    await SecretHistoryService().update_from_scan(completed_report)
            except Exception as secret_history_error:
                logger.warning(
                    "Could not update secret history for scan %s: %s",
                    scan_id,
                    scrub_text(str(secret_history_error), limit=500),
                )

        if not settings.use_mock_scanners:
            schedule_post_scan_ai(scan_id)

        try:
            scan_results_for_project = {
                "severity_distribution": findings_by_severity,
                "security_score": security_score,
                "compliance_score": compliance_score,
                "coverage": {
                    "sast": stage_coverage.get("sast", 0.0),
                    "secrets": stage_coverage.get("secrets", 0.0),
                    "deps": stage_coverage.get("deps", stage_coverage.get("dependency", 0.0)),
                    "container": stage_coverage.get("container", 0.0),
                    "iac": stage_coverage.get("iac", 0.0),
                    "dast": stage_coverage.get("dast", 0.0),
                },
                "scan_id": scan_id,
                "scan_status": terminal_status.value,
            }

            repository_url_for_update = (
                str(scan_request.repository_url)
                if scan_request.repository_url
                else None
            )
            updated_project = await project_service.update_project_from_scan(
                project_name=scan_request.project_id or "",
                scan_results=scan_results_for_project,
                repository_url=repository_url_for_update
            )
            if updated_project:
                logger.info(
                    "Updated project stats for: %s",
                    sanitize_log_value(updated_project.name),
                )
            else:
                logger.warning(
                    "Could not find project to update stats for %s: %s",
                    sanitize_log_value(str(scan_request.scan_mode.value)),
                    scrub_text(
                        str(
                            repository_url_for_update
                            or scan_request.dast_target_url
                            or project_name
                        ),
                        limit=500,
                    ),
                )
        except Exception as proj_error:
            logger.warning(
                "Could not update project stats: %s",
                scrub_text(str(proj_error), limit=500),
            )

        if scan_id in active_scans:
            del active_scans[scan_id]

        await ws_manager.notify_scan_completed(
            scan_id,
            project_name,
            total_findings,
            findings_by_severity,
            user_id=scan_user_id,
            status=terminal_status.value,
            scan_state=finish_update.scan_state,
        )
        add_scan_log(
            scan_id, "INFO",
            f"Scan completed: {total_findings} findings "
            f"({findings_by_severity.get('critical', 0)} critical, "
            f"{findings_by_severity.get('high', 0)} high, "
            f"{findings_by_severity.get('medium', 0)} medium, "
            f"{findings_by_severity.get('low', 0)} low)"
        )

        if findings_by_severity.get('critical', 0) > 0:
            for finding in detailed_findings[:5]:
                if finding.get('severity', '').lower() == 'critical':
                    await ws_manager.notify_critical_vulnerability(
                        project_name, finding.get('title', 'Critical vulnerability'),
                        'critical', user_id=scan_user_id
                    )

        try:
            from services.notifications.notification_service import NotificationService
            notification_svc = NotificationService()
            report_for_user = await ScanReport.find_one(ScanReport.scan_id == scan_id)
            if report_for_user and report_for_user.user_id:
                await notification_svc.send_scan_completed(
                    project_name=project_name,
                    scan_id=scan_id,
                    user_id=report_for_user.user_id,
                    findings_count=total_findings,
                    critical_count=findings_by_severity.get('critical', 0),
                    high_count=findings_by_severity.get('high', 0),
                    medium_count=findings_by_severity.get('medium', 0),
                    low_count=findings_by_severity.get('low', 0),
                    scan_type="Security",
                    duration=f"{scan_duration}s",
                    files_scanned=total_findings,
                    detailed_findings=detailed_findings
                )
        except Exception as notify_err:
            logger.warning(f"Failed to send scan notification: {notify_err}")

        logger.info(f"Real scan {scan_id} completed successfully with {total_findings} findings")
        return terminal_status.value

    except Exception as e:
        error_str = str(e)
        if isinstance(e, RepositoryCredentialError):
            user_error = _SCAN_CREDENTIAL_ERROR
        elif error_str.startswith("Scan timed out"):
            user_error = error_str
        elif "No space left on device" in error_str:
            user_error = "Disk space is full. Please free up disk space and try again."
        elif "document too large" in error_str.lower() or "BSONObjectTooLarge" in error_str:
            user_error = (
                "Scan findings were too large to save. Narrow the scanner "
                "selection or exclude generated/vendor directories and retry."
            )
        elif "Could not find remote ref" in error_str or "not found" in error_str.lower():
            user_error = "Branch or repository not found. Please check the repository URL and branch name."
        elif "Authentication failed" in error_str or "403" in error_str:
            user_error = "Authentication failed. The repository may be private or require access token."
        elif "timeout" in error_str.lower():
            user_error = "Connection timed out. Please check your network connection."
        else:
            user_error = error_str[:200] if len(error_str) > 200 else error_str

        user_error = scrub_text(user_error, limit=200)
        logger.error(
            "Real scan %s failed: %s",
            scan_id,
            scrub_text(error_str, limit=500),
        )
        logger.error(
            "Full real scan error: %s",
            scrub_text(traceback.format_exc(), limit=4000),
        )

        if scan_id in active_scans:
            del active_scans[scan_id]

        if tracker is not None:
            failure_update = tracker.finish("failed", message=user_error)
            failed_progress = failure_update.progress
            failed_state = failure_update.scan_state
        else:
            failed_progress = clamp_progress(
                getattr(scan_report, "progress", 0) or 0
            )
            failed_state = build_scan_state(
                _report_metadata(scan_report) if scan_report is not None else None,
                progress=failed_progress,
                status="failed",
                message=user_error,
            )
        failure_time = datetime.now(timezone.utc)
        await ScanReport.find_one(ScanReport.scan_id == scan_id).update(
            {
                "$set": {
                    "status": ScanStatus.FAILED,
                    "completed_at": failure_time,
                    "error_message": user_error,
                    "progress": failed_progress,
                    "current_scanner": None,
                    "updated_at": failure_time,
                    "metadata.scan_state": failed_state,
                }
            }
        )

        await ws_manager.notify_scan_failed(
            scan_id,
            project_name,
            user_error,
            user_id=scan_user_id,
            progress=failed_progress,
            scan_state=failed_state,
        )
        add_scan_log(scan_id, "ERROR", f"Scan failed: {user_error}")
        return "failed"

    finally:
        await clear_scan_cancelled(scan_id)
