"""Signed GitHub webhook processing and background gate evaluation."""
import hashlib
import hmac
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from config import settings
from models.gate import GateDecision, GateRun, GateStatus
from models.github_app import (
    GitHubGateConfig,
    GitHubInstallation,
    GitHubWebhookDelivery,
    normalize_full_name,
)
from models.project import Project
from services.gate import service as gate_service
from services.github_app import checks
from services.github_app.client import GitHubAppError, github_app_client
from utils.datetime_utils import ensure_utc, utc_now
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

EVENT_RE = re.compile(r"^[a-z_]{1,64}$")
DELIVERY_RE = re.compile(r"^[A-Za-z0-9-]{1,64}$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PULL_REQUEST_ACTIONS = {
    "opened",
    "synchronize",
    "reopened",
    "ready_for_review",
    "edited",
}
TERMINAL_STATUSES = (
    GateStatus.PASSED,
    GateStatus.FAILED,
    GateStatus.ERROR,
)
CHECK_SETUP_FAILED_REASON = "GitHub check setup failed"
REEVALUATION_LIMIT_REASON = "GitHub gate re-evaluation limit exceeded"


class WebhookProcessingError(Exception):
    """Webhook processing failed and a manual redelivery may retry it."""


@dataclass
class WebhookResult:
    status: str
    gate_id: Optional[str] = None
    should_start: bool = False
    delivery_id: Optional[str] = None


@dataclass
class PullRequestContext:
    installation_id: int
    pr_number: int
    base_sha: str
    head_sha: str
    repository_full_name: str
    head_repository_full_name: str
    event_at: datetime
    action: str


def valid_event_name(value: str) -> bool:
    return bool(EVENT_RE.fullmatch(value or ""))


def valid_delivery_id(value: str) -> bool:
    return bool(DELIVERY_RE.fullmatch(value or ""))


def verify_signature(raw_body: bytes, signature: Optional[str]) -> bool:
    secret = settings.github_webhook_secret
    if not secret or not signature or not signature.startswith("sha256="):
        return False
    provided = signature[len("sha256=") :]
    if len(provided) != 64 or any(
        char not in "0123456789abcdefABCDEF" for char in provided
    ):
        return False
    expected = hmac.new(
        secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, provided.lower())


def _parse_iso_utc(value) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return ensure_utc(parsed)


def _installation_id(payload: dict) -> Optional[int]:
    installation = payload.get("installation")
    if not isinstance(installation, dict):
        return None
    value = installation.get("id")
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    return value


def parse_pull_request_event(
    payload: dict, action: Optional[str]
) -> Optional[PullRequestContext]:
    """Validate a pull request event; return ``None`` when it is ignored."""
    if action not in PULL_REQUEST_ACTIONS:
        return None
    if action == "edited":
        changes = payload.get("changes")
        if not isinstance(changes, dict) or "base" not in changes:
            return None

    pull_request = payload.get("pull_request")
    repository = payload.get("repository")
    if not isinstance(pull_request, dict) or not isinstance(repository, dict):
        return None
    if pull_request.get("state") != "open":
        return None
    draft = pull_request.get("draft")
    if not isinstance(draft, bool):
        draft = False
    if draft and action != "ready_for_review":
        return None

    installation_id = _installation_id(payload)
    if installation_id is None:
        return None

    pr_number = pull_request.get("number")
    if (
        not isinstance(pr_number, int)
        or isinstance(pr_number, bool)
        or pr_number <= 0
    ):
        return None

    base = pull_request.get("base")
    head = pull_request.get("head")
    if not isinstance(base, dict) or not isinstance(head, dict):
        return None
    base_repo = base.get("repo")
    head_repo = head.get("repo")
    if not isinstance(base_repo, dict) or not isinstance(head_repo, dict):
        return None

    try:
        base_name = normalize_full_name(base_repo.get("full_name"))
        payload_name = normalize_full_name(repository.get("full_name"))
        head_name = normalize_full_name(head_repo.get("full_name"))
    except (ValueError, AttributeError, TypeError):
        return None
    if base_name != payload_name:
        return None

    base_sha = base.get("sha")
    head_sha = head.get("sha")
    if (
        not isinstance(base_sha, str)
        or not SHA_RE.fullmatch(base_sha)
        or not isinstance(head_sha, str)
        or not SHA_RE.fullmatch(head_sha)
        or base_sha == head_sha
    ):
        return None

    event_at = _parse_iso_utc(pull_request.get("updated_at"))
    if event_at is None:
        return None

    return PullRequestContext(
        installation_id=installation_id,
        pr_number=pr_number,
        base_sha=base_sha,
        head_sha=head_sha,
        repository_full_name=base_name,
        head_repository_full_name=head_name,
        event_at=event_at,
        action=action,
    )


def derive_repository_full_name(url: str) -> str:
    """Derive ``owner/repo`` from an HTTPS GitHub project URL."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme.lower() != "https":
        raise ValueError("Project repository URL must use https://")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError(
            "Project repository URL must be a plain repository URL"
        )
    if (parsed.hostname or "").lower() != settings.github_host.lower():
        raise ValueError(
            "Project repository URL is not on the configured GitHub host"
        )
    path = parsed.path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = path.split("/")
    if len(parts) != 2 or any(not part for part in parts):
        raise ValueError("Project repository URL must identify owner/repo")
    return normalize_full_name("/".join(parts))


def _installation_metadata(installation) -> Optional[dict]:
    if not isinstance(installation, dict):
        return None
    installation_id = installation.get("id")
    if not isinstance(installation_id, int) or isinstance(
        installation_id, bool
    ):
        return None
    account = installation.get("account")
    if not isinstance(account, dict):
        return None
    login = account.get("login")
    account_type = account.get("type")
    selection = installation.get("repository_selection")
    if (
        not isinstance(login, str)
        or not login.strip()
        or not isinstance(account_type, str)
        or not account_type.strip()
        or selection not in ("all", "selected")
    ):
        return None
    raw_suspended = installation.get("suspended_at")
    suspended_at = None
    if raw_suspended:
        suspended_at = _parse_iso_utc(raw_suspended)
        if suspended_at is None:
            return None
    return {
        "installation_id": installation_id,
        "account_login": login.strip(),
        "account_type": account_type.strip(),
        "repository_selection": selection,
        "suspended_at": suspended_at,
    }


async def upsert_installation(
    metadata: dict,
    *,
    suspended_at: Optional[datetime] = None,
) -> GitHubInstallation:
    """Upsert installation metadata without ever storing a token."""
    value = dict(metadata)
    if suspended_at is not None:
        value["suspended_at"] = suspended_at
    existing = await GitHubInstallation.find_one(
        {"installation_id": value["installation_id"]}
    )
    if existing is None:
        document = GitHubInstallation(**value, updated_at=utc_now())
        try:
            await document.insert()
            return document
        except DuplicateKeyError:
            existing = await GitHubInstallation.find_one(
                {"installation_id": value["installation_id"]}
            )
            if existing is None:
                raise
    for field in (
        "account_login",
        "account_type",
        "repository_selection",
        "suspended_at",
    ):
        setattr(existing, field, value.get(field))
    existing.updated_at = utc_now()
    await existing.save()
    return existing


async def _disable_installation_configs(installation_id: int) -> None:
    await GitHubGateConfig.get_motor_collection().update_many(
        {"installation_id": installation_id, "enabled": True},
        {"$set": {"enabled": False, "updated_at": utc_now()}},
    )


async def _handle_installation_event(
    action: Optional[str], payload: dict
) -> bool:
    if action not in ("created", "deleted", "suspended", "unsuspended"):
        return False
    metadata = _installation_metadata(payload.get("installation"))
    if metadata is None:
        return False
    installation_id = metadata["installation_id"]

    if action == "created":
        await upsert_installation(metadata)
        return True
    if action == "deleted":
        existing = await GitHubInstallation.find_one(
            {"installation_id": installation_id}
        )
        if existing is not None:
            await existing.delete()
        await _disable_installation_configs(installation_id)
        github_app_client.invalidate_installation_token(installation_id)
        return True
    if action == "suspended":
        existing = await GitHubInstallation.find_one(
            {"installation_id": installation_id}
        )
        if existing is not None:
            existing.suspended_at = utc_now()
            existing.updated_at = utc_now()
            await existing.save()
        github_app_client.invalidate_installation_token(installation_id)
        return True

    existing = await GitHubInstallation.find_one(
        {"installation_id": installation_id}
    )
    if existing is not None:
        existing.suspended_at = None
        existing.updated_at = utc_now()
        await existing.save()
    return True


async def _handle_installation_repositories(
    action: Optional[str], payload: dict
) -> bool:
    if action != "removed":
        return False
    installation_id = _installation_id(payload)
    if installation_id is None:
        return False
    repositories = payload.get("repositories_removed")
    if not isinstance(repositories, list):
        return False
    names = []
    for repository in repositories:
        if not isinstance(repository, dict):
            continue
        try:
            names.append(normalize_full_name(repository.get("full_name")))
        except (ValueError, AttributeError, TypeError):
            continue
    if not names:
        return False
    await GitHubGateConfig.get_motor_collection().update_many(
        {
            "installation_id": installation_id,
            "repository_full_name": {"$in": names},
        },
        {"$set": {"enabled": False, "updated_at": utc_now()}},
    )
    return True


async def sync_installations() -> int:
    """Sync installation metadata; no writes occur if listing is invalid."""
    items = await github_app_client.list_installations()
    metadata = []
    for item in items:
        parsed = _installation_metadata(item)
        if parsed is None:
            raise GitHubAppError(
                None, "GitHub App returned invalid installation data"
            )
        metadata.append(parsed)

    seen = set()
    for parsed in metadata:
        await upsert_installation(parsed)
        seen.add(parsed["installation_id"])

    now = utc_now()
    for existing in await GitHubInstallation.find_all().to_list():
        if existing.installation_id in seen or existing.suspended_at is not None:
            continue
        existing.suspended_at = now
        existing.updated_at = now
        await existing.save()
        github_app_client.invalidate_installation_token(
            existing.installation_id
        )
    return len(seen)


async def _disable_config(config: GitHubGateConfig, reason: str) -> None:
    logger.warning(
        "Disabling GitHub gate config for project=%s: %s",
        config.project_id,
        reason,
    )
    config.enabled = False
    config.updated_at = utc_now()
    await config.save()


async def resolve_project_config(
    context: PullRequestContext,
) -> Optional[tuple[Project, GitHubGateConfig, GitHubInstallation]]:
    """Resolve the enabled config, project, and installation for an event."""
    config = await GitHubGateConfig.find_one(
        {
            "installation_id": context.installation_id,
            "repository_full_name": context.repository_full_name,
            "enabled": True,
        }
    )
    if config is None:
        return None

    try:
        project = await Project.get(config.project_id)
    except Exception:
        project = None
    if project is None:
        await _disable_config(config, "project no longer exists")
        return None
    if project.repository is None:
        await _disable_config(config, "project has no repository")
        return None

    try:
        derived = derive_repository_full_name(project.repository.url)
    except ValueError as exc:
        await _disable_config(config, str(exc))
        return None
    if derived != config.repository_full_name:
        await _disable_config(config, "project repository no longer matches")
        return None

    installation = await GitHubInstallation.find_one(
        {"installation_id": context.installation_id}
    )
    if installation is None or installation.suspended_at is not None:
        return None
    return project, config, installation


async def _insert_delivery(
    delivery_id: str, event: str, action: Optional[str]
) -> Optional[GitHubWebhookDelivery]:
    delivery = GitHubWebhookDelivery(
        delivery_id=delivery_id,
        event=event,
        action=action,
        status="accepted",
    )
    try:
        await delivery.insert()
        return delivery
    except DuplicateKeyError:
        return None


def _delivery_reprocessable(
    delivery: GitHubWebhookDelivery, run: Optional[GateRun]
) -> bool:
    if delivery.status == "error":
        return True
    if delivery.status == "accepted" and delivery.gate_id is None:
        return True
    if delivery.gate_id is None:
        return False
    if run is None:
        return True
    if run.status == GateStatus.ERROR:
        return True
    return (
        run.trigger == gate_service.GITHUB_TRIGGER
        and run.status in TERMINAL_STATUSES
        and run.github_check_published_at is None
    )


async def _reset_delivery(
    delivery: GitHubWebhookDelivery, action: Optional[str]
) -> Optional[GitHubWebhookDelivery]:
    document = (
        await GitHubWebhookDelivery.get_motor_collection().find_one_and_update(
            {
                "delivery_id": delivery.delivery_id,
                "status": delivery.status,
                "gate_id": delivery.gate_id,
            },
            {
                "$set": {
                    "status": "accepted",
                    "gate_id": None,
                    "action": action,
                },
                "$inc": {"attempts": 1},
            },
            return_document=ReturnDocument.AFTER,
        )
    )
    if document is None:
        return None
    return GitHubWebhookDelivery.model_validate(document)


async def _update_delivery(
    delivery: GitHubWebhookDelivery, **fields
) -> None:
    for field, value in fields.items():
        setattr(delivery, field, value)
    try:
        await delivery.save()
    except Exception as exc:
        logger.warning(
            "GitHub delivery update failed: delivery=%s error=%s",
            delivery.delivery_id,
            scrub_text(str(exc), limit=200) or type(exc).__name__,
        )


async def _mark_delivery_error(delivery_id: str) -> None:
    delivery = await GitHubWebhookDelivery.find_one(
        {"delivery_id": delivery_id}
    )
    if delivery is None:
        return
    delivery.status = "error"
    try:
        await delivery.save()
    except Exception as exc:
        logger.warning(
            "GitHub delivery error update failed: delivery=%s error=%s",
            delivery_id,
            scrub_text(str(exc), limit=200) or type(exc).__name__,
        )


async def handle_webhook(
    event: str, delivery_id: str, payload: dict
) -> WebhookResult:
    """Process one signed delivery after the route validates the signature."""
    if event == "ping":
        return WebhookResult("ignored")

    action = payload.get("action")
    if not isinstance(action, str):
        action = None

    delivery = await _insert_delivery(delivery_id, event, action)
    if delivery is None:
        existing = await GitHubWebhookDelivery.find_one(
            {"delivery_id": delivery_id}
        )
        if existing is None:
            return WebhookResult("duplicate")
        run = None
        if existing.gate_id:
            run = await GateRun.find_one({"gate_id": existing.gate_id})
        if not _delivery_reprocessable(existing, run):
            return WebhookResult("duplicate")
        delivery = await _reset_delivery(existing, action)
        if delivery is None:
            return WebhookResult("duplicate")

    try:
        if event == "installation":
            await _handle_installation_event(action, payload)
            await _update_delivery(delivery, status="ignored")
            return WebhookResult("ignored", delivery_id=delivery_id)
        if event == "installation_repositories":
            await _handle_installation_repositories(action, payload)
            await _update_delivery(delivery, status="ignored")
            return WebhookResult("ignored", delivery_id=delivery_id)
        if event != "pull_request":
            await _update_delivery(delivery, status="ignored")
            return WebhookResult("ignored", delivery_id=delivery_id)

        context = parse_pull_request_event(payload, action)
        if context is None:
            await _update_delivery(delivery, status="ignored")
            return WebhookResult("ignored", delivery_id=delivery_id)

        resolved = await resolve_project_config(context)
        if resolved is None:
            await _update_delivery(delivery, status="ignored")
            return WebhookResult("ignored", delivery_id=delivery_id)

        project, config, _installation = resolved
        run, should_start = await gate_service.create_github_run(
            project=project,
            config=config,
            base_sha=context.base_sha,
            head_sha=context.head_sha,
            pr_number=context.pr_number,
            repository_full_name=context.repository_full_name,
            installation_id=context.installation_id,
            event_at=context.event_at,
        )
        await _update_delivery(delivery, gate_id=run.gate_id)
        return WebhookResult(
            "accepted",
            run.gate_id,
            should_start,
            delivery_id,
        )
    except Exception as exc:
        logger.error(
            "GitHub webhook processing failed: delivery=%s event=%s error=%s",
            delivery_id,
            event,
            scrub_text(str(exc), limit=300) or type(exc).__name__,
        )
        await _mark_delivery_error(delivery_id)
        raise WebhookProcessingError("Webhook processing failed") from None


def _terminal_error_fields(
    *,
    reason: str,
    message: str,
    completed_at: datetime,
    duration_seconds: Optional[float] = None,
) -> dict:
    return {
        "status": GateStatus.ERROR.value,
        "decision": GateDecision.ERROR.value,
        "reason": reason,
        "error_message": scrub_text(message, limit=1000) or reason,
        "new_findings": [],
        "scanner_errors": [],
        "scanners_used": [],
        "changed_files_count": 0,
        "base_findings_count": 0,
        "head_findings_count": 0,
        "ignored_findings_count": 0,
        "completed_at": completed_at,
        "duration_seconds": duration_seconds,
        "github_check_published_at": None,
        "github_publish_token": None,
        "github_publish_claimed_at": None,
        "github_pending": None,
        "execution_token": None,
    }


async def _fail_running(
    run: GateRun,
    execution_token: str,
    message: str,
    delivery_id: Optional[str],
) -> Optional[GateRun]:
    completed_at = utc_now()
    duration = None
    if run.started_at is not None:
        duration = (
            completed_at - ensure_utc(run.started_at)
        ).total_seconds()
    updated = await gate_service.update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "status": GateStatus.RUNNING.value,
            "execution_token": execution_token,
        },
        {
            "$set": _terminal_error_fields(
                reason=CHECK_SETUP_FAILED_REASON,
                message=message,
                completed_at=completed_at,
                duration_seconds=duration,
            )
        },
    )
    if updated is not None and delivery_id is not None:
        await _mark_delivery_error(delivery_id)
    return updated


async def _clear_stale_pending(run: GateRun) -> Optional[GateRun]:
    return await gate_service.update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "status": run.status.value,
            "completed_at": run.completed_at,
            "github_pending.event_at": run.github_pending.event_at,
            "github_pending.base_sha": run.github_pending.base_sha,
        },
        {"$set": {"github_pending": None}},
    )


async def _apply_pending(run: GateRun) -> str:
    """Apply or clear a pending snapshot. Returns reload/return/published."""
    pending = run.github_pending
    if pending is None:
        return "return"

    if (
        run.github_event_at is not None
        and ensure_utc(pending.event_at) <= ensure_utc(run.github_event_at)
    ):
        await _clear_stale_pending(run)
        # A miss means a newer pending snapshot or a new attempt arrived;
        # reload and let the loop apply the current stored state.
        return "reload"

    if run.github_reevaluation_count < gate_service.GITHUB_REEVALUATION_LIMIT:
        inputs = gate_service.build_github_evaluation_inputs(
            repository_url=run.repository_url,
            base_sha=pending.base_sha,
            head_sha=run.head_sha,
            policy=pending.policy,
            check_name=run.github_check_name or "",
            installation_id=pending.installation_id,
            pr_number=pending.pr_number,
            event_at=pending.event_at,
        )
        await gate_service.update_github_run_conditional(
            {
                "gate_id": run.gate_id,
                "status": run.status.value,
                "completed_at": run.completed_at,
                "idempotency_key": run.idempotency_key,
                "github_pending.event_at": pending.event_at,
                "github_pending.base_sha": pending.base_sha,
            },
            {
                "$set": gate_service.github_reset_set_fields(
                    inputs, run.github_reevaluation_count + 1
                )
            },
        )
        return "reload"

    completed_at = utc_now()
    updated = await gate_service.update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "status": run.status.value,
            "completed_at": run.completed_at,
            "idempotency_key": run.idempotency_key,
            "github_pending.event_at": pending.event_at,
            "github_pending.base_sha": pending.base_sha,
        },
        {
            "$set": _terminal_error_fields(
                reason=REEVALUATION_LIMIT_REASON,
                message=(
                    "Too many pull request updates arrived during evaluation"
                ),
                completed_at=completed_at,
            )
        },
    )
    if updated is None:
        return "return"
    await checks.publish_check_result(updated)
    return "published"


async def start_github_gate(
    gate_id: str, delivery_id: Optional[str] = None
) -> None:
    """Claim, scan, and publish one GitHub gate context until it settles."""
    while True:
        run = await GateRun.find_one({"gate_id": gate_id})
        if run is None or run.trigger != gate_service.GITHUB_TRIGGER:
            return

        if run.status == GateStatus.QUEUED:
            execution_token = str(uuid.uuid4())
            claimed = await gate_service.update_github_run_conditional(
                {
                    "gate_id": gate_id,
                    "status": GateStatus.QUEUED.value,
                },
                {
                    "$set": {
                        "status": GateStatus.RUNNING.value,
                        "execution_token": execution_token,
                        "started_at": utc_now(),
                        "github_publish_token": None,
                        "github_publish_claimed_at": None,
                    }
                },
            )
            if claimed is None:
                run = await GateRun.find_one({"gate_id": gate_id})
                if (
                    run is None
                    or run.trigger != gate_service.GITHUB_TRIGGER
                ):
                    return
                if run.status == GateStatus.QUEUED:
                    # The reset that produced this state scheduled its own
                    # task; do not claim work another task owns.
                    return
            else:
                run = claimed
                try:
                    check_id = await checks.start_or_reopen_check(run)
                except Exception as exc:
                    await _fail_running(
                        run,
                        execution_token,
                        str(exc),
                        delivery_id,
                    )
                    return

                try:
                    persisted = (
                        await gate_service.update_github_run_conditional(
                            {
                                "gate_id": gate_id,
                                "status": GateStatus.RUNNING.value,
                                "execution_token": execution_token,
                            },
                            {
                                "$set": {
                                    "github_check_run_id": check_id,
                                    "github_check_published_at": None,
                                }
                            },
                        )
                    )
                except Exception:
                    updated = await _fail_running(
                        run,
                        execution_token,
                        "Failed to persist the GitHub check run",
                        None,
                    )
                    if updated is not None:
                        await checks.publish_check_result(updated)
                    return
                if persisted is None:
                    return

                await gate_service.execute_gate_run(
                    gate_id, execution_token=execution_token
                )
                continue

        if run.status == GateStatus.RUNNING:
            return
        if run.status not in TERMINAL_STATUSES:
            return

        if run.github_pending is not None:
            outcome = await _apply_pending(run)
            if outcome == "reload":
                continue
            if outcome in ("return", "published"):
                return

        if run.github_check_published_at is not None:
            return
        await checks.publish_check_result(run)
        return
