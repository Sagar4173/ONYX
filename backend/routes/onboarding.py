"""Guided onboarding status and progress actions."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from config import settings
from models.project import Project
from models.report import ScanReport
from models.schedule import ScanSchedule
from models.user import User
from routes.dependencies import get_current_user
from routes.reports.report_dependencies import get_user_project_ids
from utils.datetime_utils import utc_now
from utils.onboarding_state import (
    MAX_TRACKED_STEPS,
    TRACKABLE_STEP_KEYS,
    new_onboarding_state,
    read_onboarding_state,
    write_onboarding_state,
)
from utils.url_redaction import strip_url_credentials

router = APIRouter(tags=["Onboarding"])

_IN_PROGRESS_STATUSES = {"pending", "queued", "running", "in_progress", "started"}
_COMPLETED_SCAN_STATUSES = ("completed", "partial")
_ATTENTION_STATUSES = {"failed", "cancelled", "error"}
_REPORT_PROJECTION = {
    "_id": 1,
    "scan_id": 1,
    "status": 1,
    "project_id": 1,
    "project_name": 1,
    "total_findings": 1,
    "findings_by_severity": 1,
    "created_at": 1,
    "completed_at": 1,
}


def _iso(value: Any) -> Optional[str]:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _safe_primary_project(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not isinstance(doc, dict):
        return None
    repository = doc.get("repository") if isinstance(doc.get("repository"), dict) else {}
    scan_config = doc.get("scan_config") if isinstance(doc.get("scan_config"), dict) else {}
    stats = doc.get("stats") if isinstance(doc.get("stats"), dict) else {}
    raw_scanners = scan_config.get("enabled_scanners")
    scanners = (
        [str(item) for item in raw_scanners[:24]]
        if isinstance(raw_scanners, list)
        else []
    )
    dast_target = scan_config.get("dast_target_url")
    return {
        "id": str(doc.get("_id") or doc.get("id") or ""),
        "name": str(doc.get("name") or "Project"),
        "repository_url": strip_url_credentials(str(repository.get("url") or "")),
        "branch": str(repository.get("branch") or "main"),
        "enabled_scanners": scanners,
        "dast_target_url": (
            strip_url_credentials(str(dast_target).strip())
            if isinstance(dast_target, str) and dast_target.strip()
            else None
        ),
        "host_audit_enabled": bool(scan_config.get("host_audit_enabled")),
        "auto_scan_on_push": bool(scan_config.get("auto_scan_on_push")),
        "total_scans": int(stats.get("total_scans") or 0),
        "last_scan_date": _iso(stats.get("last_scan_date")),
    }


def _safe_latest_report(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not isinstance(doc, dict):
        return None
    severities = doc.get("findings_by_severity")
    return {
        "id": str(doc.get("_id") or ""),
        "scan_id": str(doc.get("scan_id") or ""),
        "status": str(doc.get("status") or "pending").lower(),
        "project_id": str(doc.get("project_id") or "") or None,
        "project_name": doc.get("project_name") or "Project",
        "total_findings": int(doc.get("total_findings") or 0),
        "findings_by_severity": severities if isinstance(severities, dict) else {},
        "created_at": _iso(doc.get("created_at")),
        "completed_at": _iso(doc.get("completed_at")),
    }


def _build_step(
    key: str,
    label: str,
    description: str,
    *,
    complete: bool,
    step_status: str,
    action_url: Optional[str] = None,
    action_label: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "description": description,
        "complete": complete,
        "status": step_status,
        "action_url": action_url,
        "action_label": action_label,
    }


async def build_onboarding_status(user: User) -> Dict[str, Any]:
    """Compute onboarding state from real account data plus tracked actions."""
    user_id = str(user.id)
    accessible_project_ids = await get_user_project_ids(user_id)

    projects_collection = Project.get_motor_collection()
    reports_collection = ScanReport.get_motor_collection()
    schedules_collection = ScanSchedule.get_motor_collection()

    project_scope: Dict[str, Any] = {
        "$or": [
            {"owner_id": user_id},
            {"team_members.user_id": user_id},
        ],
        "status": {"$ne": "deleted"},
    }
    project_count = await projects_collection.count_documents(project_scope)
    auto_scan_count = await projects_collection.count_documents(
        {**project_scope, "scan_config.auto_scan_on_push": True}
    )
    primary_doc = None
    if project_count:
        primary_doc = await projects_collection.find_one(
            project_scope, sort=[("created_at", -1)]
        )

    access_conditions: List[Dict[str, Any]] = [{"user_id": user_id}]
    if accessible_project_ids:
        access_conditions.append({"project_id": {"$in": accessible_project_ids}})
    report_filter: Dict[str, Any] = {"$or": access_conditions}
    scan_count = await reports_collection.count_documents(report_filter)

    latest_doc = None
    latest_completed_doc = None
    if scan_count:
        latest_doc = await reports_collection.find_one(
            report_filter,
            sort=[("created_at", -1)],
            projection=_REPORT_PROJECTION,
        )
        latest_completed_doc = await reports_collection.find_one(
            {
                **report_filter,
                "status": {"$in": list(_COMPLETED_SCAN_STATUSES)},
            },
            sort=[("created_at", -1)],
            projection=_REPORT_PROJECTION,
        )

    schedule_count = await schedules_collection.count_documents(
        {"created_by": user_id}
    )

    primary_project = _safe_primary_project(primary_doc)
    latest_report = _safe_latest_report(latest_doc)
    latest_completed_report = _safe_latest_report(latest_completed_doc)

    state, has_record = read_onboarding_state(user)
    legacy_blank = not has_record and project_count == 0 and scan_count == 0
    eligible = bool(has_record or legacy_blank)
    completed_steps = set(state["completed_steps"])

    verify_complete = (
        bool(getattr(user, "is_email_verified", False))
        or not settings.require_email_verification
    )
    has_completed_scan = latest_completed_report is not None
    latest_status = str(latest_report.get("status") or "").lower() if latest_report else ""
    scan_in_progress = not has_completed_scan and latest_status in _IN_PROGRESS_STATUSES
    scan_needs_attention = (
        not has_completed_scan and latest_status in _ATTENTION_STATUSES
    )
    review_complete = "review_findings" in completed_steps

    primary_project_id = primary_project.get("id") if primary_project else None
    scan_project_id = (
        (latest_report or {}).get("project_id") or primary_project_id
    )
    project_action_url = (
        f"/project/{primary_project_id}" if primary_project_id else "/projects/new"
    )
    scan_action_url = (
        f"/project/{scan_project_id}" if scan_project_id else "/projects/new"
    )
    report_action_url = (
        f"/report/{latest_completed_report['id']}"
        if latest_completed_report and latest_completed_report.get("id")
        else None
    )

    verify_step = _build_step(
        "verify_email",
        "Verify your email",
        (
            "Email confirmed. Recovery and security alerts can reach you."
            if verify_complete
            else "Use the verification banner at the top of the app to resend your link."
        ),
        complete=verify_complete,
        step_status="complete" if verify_complete else "todo",
    )

    create_step = _build_step(
        "create_project",
        "Connect a repository",
        (
            f"{primary_project['name']} is connected and ready to scan."
            if primary_project
            else "Create your first project and choose the scanners to run."
        ),
        complete=project_count > 0,
        step_status="complete" if project_count > 0 else "todo",
        action_url=project_action_url,
        action_label=(
            "Open project" if project_count > 0 else "Create project"
        ),
    )

    if has_completed_scan:
        run_status = "complete"
        run_description = "Baseline scan complete. Findings are ready to review."
        run_label = "Open project"
    elif scan_in_progress:
        run_status = "in_progress"
        run_description = (
            "Your first scan is running. Watch progress live on the project page."
        )
        run_label = "Watch live scan"
    elif scan_needs_attention:
        run_status = "attention"
        run_description = (
            "Your last scan did not complete. Open the project to inspect it and "
            "run another scan."
        )
        run_label = "Open project to retry"
    else:
        run_status = "todo"
        run_description = (
            "Start a baseline scan and watch every scanner report live."
        )
        run_label = "Start first scan"

    run_step = _build_step(
        "run_first_scan",
        "Run your first scan",
        run_description,
        complete=has_completed_scan,
        step_status=run_status,
        action_url=scan_action_url,
        action_label=run_label,
    )

    if review_complete:
        review_step = _build_step(
            "review_findings",
            "Review findings",
            "First report reviewed. Your baseline posture is on the dashboard.",
            complete=True,
            step_status="complete",
            action_url=report_action_url,
            action_label="Open latest report" if report_action_url else None,
        )
    elif latest_completed_report:
        review_step = _build_step(
            "review_findings",
            "Review findings",
            "Open the report to inspect and triage what matters.",
            complete=False,
            step_status="todo",
            action_url=report_action_url,
            action_label="Review findings",
        )
    else:
        review_step = _build_step(
            "review_findings",
            "Review findings",
            "Available once your first scan finishes.",
            complete=False,
            step_status="todo",
        )

    steps: List[Dict[str, Any]] = [verify_step, create_step, run_step, review_step]

    automation_complete = auto_scan_count > 0 or schedule_count > 0
    if auto_scan_count > 0 and primary_project_id:
        automation_url = f"/project/{primary_project_id}?tab=settings"
    elif schedule_count > 0:
        automation_url = "/scheduled-scans"
    elif primary_project_id:
        automation_url = f"/project/{primary_project_id}?tab=settings"
    else:
        automation_url = "/projects/new"
    optional_steps: List[Dict[str, Any]] = [
        _build_step(
            "automation",
            "Keep scanning automatically",
            "Enable auto-scan on push or add a recurring schedule.",
            complete=automation_complete,
            step_status="complete" if automation_complete else "todo",
            action_url=automation_url,
            action_label="Review automation",
        )
    ]

    required_complete = sum(1 for step in steps if step["complete"])
    all_required_complete = required_complete == len(steps)

    if eligible:
        completed = bool(state["completed"] or all_required_complete)
        dismissed = bool(state["dismissed"])
        show_checklist = not completed and not dismissed
        should_show_welcome = (
            show_checklist and project_count == 0 and scan_count == 0
        )
        completed_at = (
            state["completed_at"]
            if has_record and state["completed"]
            else (state["updated_at"] if has_record and all_required_complete else None)
        )
    else:
        # Existing accounts created before onboarding existed should not be
        # interrupted by a welcome flow after upgrade.
        completed = True
        dismissed = False
        show_checklist = False
        should_show_welcome = False
        completed_at = None

    next_step = None
    if eligible and not completed and not dismissed:
        next_step = next(
            (step["key"] for step in steps if not step["complete"]), None
        )

    completion_percent = (
        100 if not eligible else round((required_complete / len(steps)) * 100)
    )
    return {
        "version": 1,
        "eligible": eligible,
        "completed": completed,
        "dismissed": dismissed,
        "should_show_welcome": should_show_welcome,
        "show_checklist": show_checklist,
        "next_step": next_step,
        "steps": steps,
        "optional_steps": optional_steps,
        "counts": {
            "projects": project_count,
            "scans": scan_count,
            "schedules": schedule_count,
            "auto_scan_projects": auto_scan_count,
        },
        "primary_project": primary_project,
        "latest_report": latest_report,
        "latest_completed_report": latest_completed_report,
        "completion": {
            "completed": required_complete,
            "total": len(steps),
            "percent": completion_percent,
        },
        "started_at": state["started_at"] if has_record else None,
        "completed_at": completed_at,
        "dismissed_at": state["dismissed_at"] if has_record else None,
        "updated_at": state["updated_at"] if has_record else None,
    }


async def _save_onboarding_state(user: User, state: Dict[str, Any]) -> None:
    now = utc_now()
    state["updated_at"] = now.isoformat()
    write_onboarding_state(user, state)
    user.updated_at = now
    await user.save()


@router.get("/onboarding/status")
async def get_onboarding_status(
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    result = await build_onboarding_status(current_user)
    _state, has_record = read_onboarding_state(current_user)
    if result["eligible"] and not has_record:
        # Persist the record on first view for blank legacy accounts so a
        # project created next does not make the guide look like legacy data.
        await _save_onboarding_state(current_user, new_onboarding_state())
        result = await build_onboarding_status(current_user)
    return result


@router.post("/onboarding/steps/{step_key}")
async def complete_onboarding_step(
    step_key: str,
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    if step_key not in TRACKABLE_STEP_KEYS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unknown onboarding step",
        )
    state, _has_record = read_onboarding_state(current_user)
    completed_steps = list(state["completed_steps"])
    if step_key not in completed_steps:
        completed_steps.append(step_key)
    state["completed_steps"] = completed_steps[:MAX_TRACKED_STEPS]
    await _save_onboarding_state(current_user, state)

    result = await build_onboarding_status(current_user)
    if result["eligible"] and result["completed"] and not state["completed"]:
        state["completed"] = True
        state["completed_at"] = utc_now().isoformat()
        await _save_onboarding_state(current_user, state)
        result["completed_at"] = state["completed_at"]
        result["updated_at"] = state["updated_at"]
    return result


@router.post("/onboarding/dismiss")
async def dismiss_onboarding(
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    state, _has_record = read_onboarding_state(current_user)
    state["dismissed"] = True
    state["dismissed_at"] = utc_now().isoformat()
    await _save_onboarding_state(current_user, state)
    return await build_onboarding_status(current_user)


@router.post("/onboarding/restart")
async def restart_onboarding(
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    state = new_onboarding_state()
    await _save_onboarding_state(current_user, state)
    return await build_onboarding_status(current_user)
