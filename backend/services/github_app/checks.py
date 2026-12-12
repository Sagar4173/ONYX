"""GitHub check-run rendering, resolution, and serialized publishing."""
import logging
import uuid
from datetime import timedelta
from typing import Any, Dict, List, Optional

from pymongo import ReturnDocument

from models.base import SeverityLevel
from models.gate import GateDecision, GateRun, GateStatus
from services.github_app.client import GitHubAppError, github_app_client
from utils.datetime_utils import ensure_utc, utc_now
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

TERMINAL_STATUSES = (GateStatus.PASSED, GateStatus.FAILED, GateStatus.ERROR)
TERMINAL_VALUES = tuple(status.value for status in TERMINAL_STATUSES)
PUBLISH_CLAIM_SECONDS = 300
MAX_ANNOTATIONS = 50
MAX_SUMMARY_CHARS = 60_000
_START_OUTPUT = {
    "title": "ONYX Security Gate is running",
    "summary": "Scanning the pull request for new critical/high findings.",
}
_REOPEN_OUTPUT = {
    "title": "ONYX Security Gate is running",
    "summary": "Re-running the security gate.",
}


class CheckContextCollision(GitHubAppError):
    """A same-name check belongs to another GitHub App."""

    def __init__(self):
        super().__init__(
            409,
            "A check run with this name belongs to another GitHub App",
        )


def _run_from_doc(document: Optional[dict]) -> Optional[GateRun]:
    if document is None:
        return None
    return GateRun.model_validate(document)


def _escape_markdown(value: str, limit: int = 1_000) -> str:
    text = (value or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = "".join(
        char for char in text if char in "\n\t" or ord(char) >= 32
    )
    controls = set("\\`*_{}[]()#+-.!|~")
    escaped = "".join(f"\\{char}" if char in controls else char for char in text)
    return escaped[:limit]


def _safe_plain(value: str, limit: int) -> str:
    text = "".join(
        char for char in (value or "") if char in "\n\t" or ord(char) >= 32
    )
    return text.strip()[:limit]


def _safe_path(path: str) -> Optional[str]:
    value = (path or "").strip()
    if not value or "\\" in value or value.startswith("/"):
        return None
    if len(value) > 1 and value[1] == ":":
        return None
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    return value


def _severity(finding) -> SeverityLevel:
    try:
        return SeverityLevel(finding.severity)
    except ValueError:
        return SeverityLevel.INFO


def _annotation_level(severity: SeverityLevel) -> str:
    if severity in (SeverityLevel.CRITICAL, SeverityLevel.HIGH):
        return "failure"
    if severity == SeverityLevel.MEDIUM:
        return "warning"
    return "notice"


def _blocking_count(run: GateRun) -> int:
    failing = set(run.policy.fail_on_new)
    return sum(1 for finding in run.new_findings if _severity(finding) in failing)


def conclusion_for_run(run: GateRun) -> str:
    if run.status == GateStatus.ERROR or run.decision == GateDecision.ERROR:
        return "failure"
    if run.decision == GateDecision.FAIL:
        return "failure"
    if not run.new_findings and not run.scanner_errors:
        return "success"
    return "neutral"


def title_for_run(run: GateRun) -> str:
    if run.status == GateStatus.ERROR or run.decision == GateDecision.ERROR:
        return "ONYX gate could not complete"
    blocking = _blocking_count(run)
    if run.decision == GateDecision.FAIL or blocking:
        return f"{blocking} new blocking finding{'s' if blocking != 1 else ''}"
    if run.new_findings:
        count = len(run.new_findings)
        return f"{count} non-blocking finding{'s' if count != 1 else ''}"
    if run.scanner_errors:
        count = len(run.scanner_errors)
        return f"{count} scanner error{'s' if count != 1 else ''}"
    return "No new findings"


def render_summary(run: GateRun) -> str:
    label = (run.decision.value if run.decision else run.status.value).upper()
    counts = run.new_findings_by_severity()
    blocking = _blocking_count(run)
    detail = ", ".join(
        f"{severity.value}: {counts.get(severity.value, 0)}"
        for severity in run.policy.fail_on_new
        if counts.get(severity.value, 0)
    )
    blocking_line = f"New blocking findings: {blocking}"
    if detail:
        blocking_line += f" ({detail})"
    scanners = ", ".join(run.scanners_used) if run.scanners_used else "none"
    lines = [
        f"## ONYX Security Gate: {label}",
        "",
        blocking_line,
        f"Other new findings: {max(len(run.new_findings) - blocking, 0)}",
        f"Changed files: {run.changed_files_count}",
        (
            f"Base findings: {run.base_findings_count}; "
            f"head findings: {run.head_findings_count}; "
            f"ignored: {run.ignored_findings_count}"
        ),
        f"Scanners: {scanners}",
        f"Scanner errors: {len(run.scanner_errors)}",
    ]
    for message in run.scanner_errors[:5]:
        lines.append(f"- {_escape_markdown(message, 200)}")
    lines.extend(["", f"Gate ID: `{run.gate_id}`"])
    return "\n".join(lines)[:MAX_SUMMARY_CHARS]


def build_annotations(run: GateRun) -> List[Dict[str, Any]]:
    annotations: List[Dict[str, Any]] = []
    for finding in run.new_findings:
        path = _safe_path(finding.file)
        if path is None:
            logger.warning(
                "Skipping annotation with unsafe path: gate_id=%s", run.gate_id
            )
            continue
        severity = _severity(finding)
        line = max(int(finding.line or 0), 1)
        title = _safe_plain(finding.rule_id or finding.title or "ONYX finding", 255)
        message = _safe_plain(
            f"{finding.rule_id}: {finding.title}\n{finding.description}", 1_000
        )
        annotations.append(
            {
                "path": path,
                "start_line": line,
                "end_line": line,
                "annotation_level": _annotation_level(severity),
                "message": message,
                "title": title,
            }
        )
        if len(annotations) == MAX_ANNOTATIONS:
            break
    return annotations


def build_check_output(run: GateRun) -> Dict[str, Any]:
    summary = render_summary(run)
    if len(run.new_findings) > MAX_ANNOTATIONS:
        summary += (
            f"\n\nShowing first {MAX_ANNOTATIONS} of "
            f"{len(run.new_findings)} findings."
        )
    return {
        "title": title_for_run(run),
        "summary": summary[:MAX_SUMMARY_CHARS],
        "annotations": build_annotations(run),
    }


def _start_payload(run: GateRun) -> Dict[str, Any]:
    return {
        "name": run.github_check_name,
        "head_sha": run.head_sha,
        "status": "in_progress",
        "external_id": run.gate_id,
        "output": dict(_START_OUTPUT),
    }


def _reopen_payload() -> Dict[str, Any]:
    return {"status": "in_progress", "output": dict(_REOPEN_OUTPUT)}


def _completed_payload(run: GateRun) -> Dict[str, Any]:
    completed_at = ensure_utc(run.completed_at or utc_now())
    return {
        "status": "completed",
        "conclusion": conclusion_for_run(run),
        "completed_at": completed_at.isoformat().replace("+00:00", "Z"),
        "output": build_check_output(run),
    }


def _check_matches(check: dict, gate_id: str) -> bool:
    return str(check.get("external_id") or "") == gate_id


def _check_id(check: dict) -> int:
    return int(check["id"])


def _require_context(run: GateRun) -> tuple[str, int, str]:
    if (
        not run.github_repository_full_name
        or run.github_installation_id is None
        or not run.github_check_name
    ):
        raise GitHubAppError(None, "GitHub check context is incomplete")
    return (
        run.github_repository_full_name,
        run.github_installation_id,
        run.github_check_name,
    )


async def start_or_reopen_check(run: GateRun) -> int:
    """Return an in-progress check ID for this gate run."""
    full_name, installation_id, check_name = _require_context(run)

    if run.github_check_run_id is not None:
        try:
            await github_app_client.update_check_run(
                full_name,
                installation_id,
                run.github_check_run_id,
                _reopen_payload(),
            )
            return run.github_check_run_id
        except GitHubAppError as exc:
            if exc.status_code != 404:
                raise

    checks = await github_app_client.list_check_runs(
        full_name, installation_id, run.head_sha, check_name
    )
    matches = [check for check in checks if _check_matches(check, run.gate_id)]
    if matches:
        for check in matches:
            await github_app_client.update_check_run(
                full_name,
                installation_id,
                _check_id(check),
                _reopen_payload(),
            )
        if len(matches) > 1:
            logger.warning(
                "Multiple check runs share gate_id=%s; reopened all", run.gate_id
            )
        return _check_id(matches[0])
    if checks:
        raise CheckContextCollision()

    created = await github_app_client.create_check_run(
        full_name, installation_id, _start_payload(run)
    )
    return _check_id(created)


async def _claim_publish(run: GateRun, token: str) -> Optional[GateRun]:
    cutoff = utc_now() - timedelta(seconds=PUBLISH_CLAIM_SECONDS)
    document = await GateRun.get_motor_collection().find_one_and_update(
        {
            "gate_id": run.gate_id,
            "trigger": "github_app",
            "status": {"$in": list(TERMINAL_VALUES)},
            "completed_at": run.completed_at,
            "github_check_published_at": None,
            "$or": [
                {"github_publish_token": None},
                {"github_publish_claimed_at": None},
                {"github_publish_claimed_at": {"$lt": cutoff}},
            ],
        },
        {
            "$set": {
                "github_publish_token": token,
                "github_publish_claimed_at": utc_now(),
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    return _run_from_doc(document)


async def _mark_published(run: GateRun, token: str, check_id: int) -> None:
    await GateRun.get_motor_collection().find_one_and_update(
        {"gate_id": run.gate_id, "github_publish_token": token},
        {
            "$set": {
                "github_check_published_at": utc_now(),
                "github_check_run_id": check_id,
                "github_publish_token": None,
                "github_publish_claimed_at": None,
            }
        },
        return_document=ReturnDocument.AFTER,
    )


async def _clear_publish_claim(run: GateRun, token: str) -> None:
    await GateRun.get_motor_collection().find_one_and_update(
        {"gate_id": run.gate_id, "github_publish_token": token},
        {
            "$set": {
                "github_publish_token": None,
                "github_publish_claimed_at": None,
            }
        },
        return_document=ReturnDocument.AFTER,
    )


async def _mark_collision(run: GateRun, token: str) -> None:
    reason = "A check run with this name belongs to another GitHub App"
    await GateRun.get_motor_collection().find_one_and_update(
        {
            "gate_id": run.gate_id,
            "github_publish_token": token,
            "completed_at": run.completed_at,
        },
        {
            "$set": {
                "status": GateStatus.ERROR.value,
                "decision": GateDecision.ERROR.value,
                "reason": reason,
                "error_message": reason,
                "new_findings": [],
                "scanner_errors": [],
                "scanners_used": [],
                "changed_files_count": 0,
                "base_findings_count": 0,
                "head_findings_count": 0,
                "ignored_findings_count": 0,
                "github_check_run_id": None,
                "github_check_published_at": None,
                "github_publish_token": None,
                "github_publish_claimed_at": None,
                "github_pending": None,
                "execution_token": None,
            }
        },
        return_document=ReturnDocument.AFTER,
    )


def _without_annotations(payload: dict) -> dict:
    output = dict(payload.get("output") or {})
    output["annotations"] = []
    return {**payload, "output": output}


async def _update_completed(
    run: GateRun, check_id: int, payload: dict
) -> None:
    full_name, installation_id, _ = _require_context(run)
    try:
        await github_app_client.update_check_run(
            full_name, installation_id, check_id, payload
        )
    except GitHubAppError as exc:
        if exc.status_code != 422 or not payload.get("output", {}).get("annotations"):
            raise
        logger.warning(
            "GitHub rejected annotations for gate_id=%s; retrying without them",
            run.gate_id,
        )
        await github_app_client.update_check_run(
            full_name, installation_id, check_id, _without_annotations(payload)
        )


async def _create_completed(run: GateRun, payload: dict) -> dict:
    full_name, installation_id, _ = _require_context(run)
    create_payload = {
        "name": run.github_check_name,
        "head_sha": run.head_sha,
        "external_id": run.gate_id,
        **payload,
    }
    try:
        return await github_app_client.create_check_run(
            full_name, installation_id, create_payload
        )
    except GitHubAppError as exc:
        if exc.status_code != 422 or not payload.get("output", {}).get("annotations"):
            raise
        logger.warning(
            "GitHub rejected annotations for gate_id=%s; creating without them",
            run.gate_id,
        )
        return await github_app_client.create_check_run(
            full_name,
            installation_id,
            _without_annotations(create_payload),
        )


async def publish_check_result(run: GateRun) -> bool:
    """Publish a terminal GitHub result, serialized by a per-attempt claim."""
    if (
        run.trigger != "github_app"
        or run.status not in TERMINAL_STATUSES
        or run.completed_at is None
    ):
        return False
    try:
        _require_context(run)
    except GitHubAppError as exc:
        logger.error("Cannot publish gate_id=%s: %s", run.gate_id, exc.safe_message)
        return False

    token = str(uuid.uuid4())
    claimed = await _claim_publish(run, token)
    if claimed is None:
        return False
    run = claimed
    check_id = run.github_check_run_id

    try:
        payload = _completed_payload(run)
        if check_id is not None:
            try:
                await _update_completed(run, check_id, payload)
            except GitHubAppError as exc:
                if exc.status_code != 404:
                    raise
                check_id = None

        if check_id is None:
            full_name, installation_id, check_name = _require_context(run)
            checks = await github_app_client.list_check_runs(
                full_name, installation_id, run.head_sha, check_name
            )
            matches = [check for check in checks if _check_matches(check, run.gate_id)]
            if matches:
                for check in matches:
                    await _update_completed(run, _check_id(check), payload)
                if len(matches) > 1:
                    logger.warning(
                        "Multiple check runs share gate_id=%s; completed all",
                        run.gate_id,
                    )
                check_id = _check_id(matches[0])
            elif checks:
                await _mark_collision(run, token)
                logger.warning(
                    "GitHub check context collision: repo=%s sha=%s name=%s",
                    run.github_repository_full_name,
                    run.head_sha,
                    run.github_check_name,
                )
                return False
            else:
                created = await _create_completed(run, payload)
                check_id = _check_id(created)

        await _mark_published(run, token, check_id)
        return True
    except Exception as exc:
        logger.warning(
            "GitHub check publish failed: gate_id=%s error=%s",
            run.gate_id,
            scrub_text(str(exc), limit=300) or type(exc).__name__,
        )
        await _clear_publish_claim(run, token)
        return False
