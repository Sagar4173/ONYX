"""Project resolution, idempotency, and orchestration for the PR gate."""
import hashlib
import json
import logging
import uuid
from typing import Optional
from urllib.parse import urlparse

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from config import settings
from models.gate import (
    GATE_PROFILE_VERSION,
    GateDecision,
    GatePolicy,
    GateRequest,
    GateRun,
    GateStatus,
    cleared_result_fields,
)
from models.github_app import GitHubGateConfig, GitHubInstallation
from models.project import Project
from services.gate.diff import detect_changed_files
from services.gate.matching import compare_findings
from services.gate.policy import compute_policy_hash, evaluate_policy
from services.gate.scanner import run_gate_scan
from services.github_app.client import GitHubAppError, github_app_client
from services.infrastructure.project_service import ProjectService
from services.infrastructure.repository_credentials import (
    resolve_project_write_credential,
)
from utils.datetime_utils import ensure_utc, utc_now
from utils.log_sanitization import sanitize_log_value
from utils.repo_clone import GitRepoCloner, RepoCloneError, validate_repo_url
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

PROFILE_VERSION = GATE_PROFILE_VERSION
IDEMPOTENCY_VERSION = 2
GITHUB_TRIGGER = "github_app"
GITHUB_POLICY_SOURCE = "server"
GITHUB_SYSTEM_ACTOR = "system:github-app"
GITHUB_REEVALUATION_LIMIT = 2
TERMINAL_GATE_STATUSES = (
    GateStatus.PASSED,
    GateStatus.FAILED,
    GateStatus.ERROR,
)
TERMINAL_GATE_VALUES = tuple(
    status.value for status in TERMINAL_GATE_STATUSES
)
project_service = ProjectService()


class GateError(Exception):
    """Base class for expected gate failures."""


class GateValidationError(GateError):
    """The request cannot be scanned as supplied."""


class GateProjectNotFound(GateError):
    """No ONYX project is registered for the repository."""


class GatePermissionDenied(GateError):
    """The caller does not have project scan permission."""


class GateNotFound(GateError):
    """The gate run does not exist or is not visible to the caller."""


def _normalize_scp_url(value: str) -> Optional[str]:
    """Convert ``git@host:path`` to a canonical ``ssh://`` URL.

    ``urlparse`` treats SCP-style remotes as opaque paths, which would make
    host matching and idempotency depend on how the caller spelled the URL.
    """
    if "://" in value or "@" not in value or ":" not in value:
        return None
    user, rest = value.split("@", 1)
    host, path = rest.split(":", 1)
    path = path.strip("/")
    if not user or not host or not path:
        return None
    if path.endswith(".git"):
        path = path[:-4]
    return f"ssh://{user}@{host.lower()}/{path}"


def normalize_repository_url(url: str) -> str:
    """Normalize a repository URL for storage and idempotency.

    Drops a trailing ``.git`` and trailing slash, lowercases the host, and
    removes credentials through :func:`validate_repo_url` before this point.
    """
    value = url.strip()
    scp_url = _normalize_scp_url(value)
    if scp_url is not None:
        return scp_url

    parsed = urlparse(value)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if not scheme or not host:
        return value.rstrip("/")

    host_for_url = f"[{host}]" if ":" in host else host
    netloc = host_for_url
    if parsed.port:
        netloc = f"{host_for_url}:{parsed.port}"
    if scheme == "ssh" and parsed.username and parsed.password is None:
        netloc = f"{parsed.username}@{netloc}"
    path = parsed.path.rstrip("/")
    if path.endswith(".git"):
        path = path[:-4]
    return f"{scheme}://{netloc}{path}"


def repository_url_variants(url: str) -> list[str]:
    """Return stored-URL forms that should match the same repository."""
    normalized = normalize_repository_url(url)
    variants = {
        url.strip(),
        url.strip().rstrip("/"),
        normalized,
        normalized + "/",
        normalized + ".git",
        normalized + ".git/",
    }
    parsed = urlparse(normalized)
    if parsed.scheme == "ssh" and parsed.username and parsed.hostname and not parsed.port:
        scp_form = f"{parsed.username}@{parsed.hostname}:{parsed.path.lstrip('/')}"
        variants.update({scp_form, scp_form + ".git", scp_form + "/"})
    return [variant for variant in variants if variant]


async def resolve_project(payload: GateRequest) -> Project:
    """Validate clone URLs and resolve the registered ONYX project."""
    try:
        validate_repo_url(payload.repository_url)
        if payload.head_repository_url:
            validate_repo_url(payload.head_repository_url)
    except RepoCloneError as exc:
        raise GateValidationError(str(exc)) from exc

    variants = repository_url_variants(payload.repository_url)
    project = await Project.find_one({"repository.url": {"$in": variants}})
    if project is None:
        raise GateProjectNotFound(payload.repository_url)
    return project


async def _require_scan_permission(project: Project, user_id: str) -> None:
    if not await project_service.user_has_permission(project, user_id, "scan"):
        raise GatePermissionDenied(str(project.id))


def build_idempotency_key(
    repository_url: str,
    base_sha: str,
    head_sha: str,
    head_repository_url: Optional[str],
    policy_hash: str,
    trigger: str = "api",
    check_name: str = "",
    installation_id: Optional[int] = None,
) -> str:
    canonical = json.dumps(
        {
            "version": IDEMPOTENCY_VERSION,
            "trigger": trigger,
            "check_name": check_name,
            "repository_url": normalize_repository_url(repository_url),
            "base_sha": base_sha,
            "head_sha": head_sha,
            "head_repository_url": (
                normalize_repository_url(head_repository_url)
                if head_repository_url
                else ""
            ),
            "profile_version": PROFILE_VERSION,
            "policy_hash": policy_hash,
            "installation_id": installation_id,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _should_reset(existing: GateRun, payload: GateRequest) -> bool:
    """Only force and error recovery reset a terminal API run."""
    terminal = {
        GateStatus.PASSED,
        GateStatus.FAILED,
        GateStatus.ERROR,
    }
    if existing.status not in terminal:
        return False
    if payload.force:
        return True
    return existing.status == GateStatus.ERROR


def _reset_run(run: GateRun, payload: GateRequest) -> None:
    run.base_sha = payload.base_sha
    run.head_repository_url = (
        normalize_repository_url(payload.head_repository_url)
        if payload.head_repository_url
        else None
    )
    run.policy = payload.policy
    run.status = GateStatus.QUEUED
    run.decision = None
    run.reason = ""
    run.new_findings = []
    run.scanner_errors = []
    run.scanners_used = []
    run.changed_files_count = 0
    run.base_findings_count = 0
    run.head_findings_count = 0
    run.ignored_findings_count = 0
    run.started_at = None
    run.completed_at = None
    run.duration_seconds = None
    run.error_message = None
    run.created_at = utc_now()
    run.idempotency_version = IDEMPOTENCY_VERSION
    run.github_pending = None
    run.github_check_published_at = None
    run.github_publish_token = None
    run.github_publish_claimed_at = None
    run.execution_token = None


async def create_or_reset_run(
    payload: GateRequest,
    user_id: str,
) -> tuple[GateRun, bool]:
    """Create a run, reuse a cached run, or reset a terminal run.

    Returns ``(run, reused)``. ``reused`` is True when the caller should return
    the existing run without starting a background execution.
    """
    project = await resolve_project(payload)
    await _require_scan_permission(project, user_id)

    if payload.force and not await project_service.user_has_permission(
        project, user_id, "manage_settings"
    ):
        raise GatePermissionDenied(str(project.id))

    policy_hash = compute_policy_hash(payload.policy)
    key = build_idempotency_key(
        payload.repository_url,
        payload.base_sha,
        payload.head_sha,
        payload.head_repository_url,
        policy_hash,
    )

    existing = await GateRun.find_one({"idempotency_key": key})
    if existing is not None:
        if _should_reset(existing, payload):
            _reset_run(existing, payload)
            await existing.save()
            logger.info(
                "Gate run reset: gate_id=%s head_sha=%s base_sha=%s",
                sanitize_log_value(existing.gate_id),
                sanitize_log_value(existing.head_sha),
                sanitize_log_value(existing.base_sha),
            )
            return existing, False
        logger.info(
            "Gate run reused: gate_id=%s status=%s",
            sanitize_log_value(existing.gate_id),
            sanitize_log_value(existing.status),
        )
        return existing, True

    run = GateRun(
        gate_id=str(uuid.uuid4()),
        project_id=str(project.id),
        repository_url=normalize_repository_url(payload.repository_url),
        head_repository_url=(
            normalize_repository_url(payload.head_repository_url)
            if payload.head_repository_url
            else None
        ),
        base_sha=payload.base_sha,
        head_sha=payload.head_sha,
        profile_version=PROFILE_VERSION,
        policy=payload.policy,
        policy_hash=policy_hash,
        idempotency_key=key,
        idempotency_version=IDEMPOTENCY_VERSION,
        created_by=user_id,
    )
    try:
        await run.insert()
    except DuplicateKeyError:
        existing = await GateRun.find_one({"idempotency_key": key})
        if existing is None:
            raise
        if _should_reset(existing, payload):
            _reset_run(existing, payload)
            await existing.save()
            return existing, False
        return existing, True

    logger.info(
        "Gate run created: gate_id=%s repository=%s head_sha=%s",
        run.gate_id,
        run.repository_url,
        run.head_sha,
    )
    return run, False


def build_github_evaluation_inputs(
    *,
    repository_url: str,
    base_sha: str,
    head_sha: str,
    policy: GatePolicy,
    check_name: str,
    installation_id: int,
    pr_number: int,
    event_at,
) -> dict:
    """Build the stored inputs and idempotency key for one evaluation."""
    policy_hash = compute_policy_hash(policy)
    key = build_idempotency_key(
        repository_url,
        base_sha,
        head_sha,
        None,
        policy_hash,
        trigger=GITHUB_TRIGGER,
        check_name=check_name,
        installation_id=installation_id,
    )
    return {
        "base_sha": base_sha,
        "policy": policy.model_dump(mode="json"),
        "policy_hash": policy_hash,
        "github_installation_id": installation_id,
        "github_pr_number": pr_number,
        "github_event_at": event_at,
        "idempotency_key": key,
    }


def github_reset_set_fields(inputs: dict, reevaluation_count: int) -> dict:
    """Fields for a conditional reset to ``QUEUED``."""
    return {
        **inputs,
        **cleared_result_fields(),
        "status": GateStatus.QUEUED.value,
        "created_at": utc_now(),
        "github_reevaluation_count": reevaluation_count,
    }


async def update_github_run_conditional(
    filter_doc: dict,
    update_doc: dict,
) -> Optional[GateRun]:
    """Apply a conditional update and parse the returned raw document."""
    document = await GateRun.get_motor_collection().find_one_and_update(
        filter_doc,
        update_doc,
        return_document=ReturnDocument.AFTER,
    )
    if document is None:
        return None
    return GateRun.model_validate(document)


def _is_stale_github_event(run: GateRun, event_at) -> bool:
    event_at = ensure_utc(event_at)
    if run.github_event_at is not None:
        if event_at < ensure_utc(run.github_event_at):
            return True
    if run.github_pending is not None:
        if ensure_utc(run.github_pending.event_at) > event_at:
            return True
    return False


def _stale_should_start(run: GateRun) -> bool:
    if run.status == GateStatus.QUEUED:
        return True
    if run.status in TERMINAL_GATE_STATUSES:
        return (
            run.github_check_published_at is None
            or run.github_pending is not None
        )
    return False


def _pending_snapshot(inputs: dict) -> dict:
    return {
        "base_sha": inputs["base_sha"],
        "policy": inputs["policy"],
        "installation_id": inputs["github_installation_id"],
        "pr_number": inputs["github_pr_number"],
        "event_at": inputs["github_event_at"],
    }


async def _apply_github_event(
    run: GateRun,
    *,
    base_sha: str,
    head_sha: str,
    policy: GatePolicy,
    pr_number: int,
    installation_id: int,
    event_at,
) -> Optional[tuple[GateRun, bool]]:
    """Apply one event to an existing run, or return ``None`` on a lost race."""
    if _is_stale_github_event(run, event_at):
        return run, _stale_should_start(run)

    inputs = build_github_evaluation_inputs(
        repository_url=run.repository_url,
        base_sha=base_sha,
        head_sha=head_sha,
        policy=policy,
        check_name=run.github_check_name or "",
        installation_id=installation_id,
        pr_number=pr_number,
        event_at=event_at,
    )

    if inputs["idempotency_key"] == run.idempotency_key:
        if (
            run.status in TERMINAL_GATE_STATUSES
            and run.github_pending is not None
        ):
            updated = await update_github_run_conditional(
                {
                    "gate_id": run.gate_id,
                    "status": {"$in": list(TERMINAL_GATE_VALUES)},
                    "completed_at": run.completed_at,
                    "github_pending.event_at": run.github_pending.event_at,
                    "github_pending.base_sha": run.github_pending.base_sha,
                },
                {"$set": {"github_pending": None}},
            )
            if updated is None:
                return None
            run = updated

        if run.status == GateStatus.ERROR:
            updated = await update_github_run_conditional(
                {
                    "gate_id": run.gate_id,
                    "status": GateStatus.ERROR.value,
                    "completed_at": run.completed_at,
                    "idempotency_key": run.idempotency_key,
                },
                {
                    "$set": github_reset_set_fields(
                        inputs, run.github_reevaluation_count
                    )
                },
            )
            if updated is None:
                return None
            return updated, True

        if run.status == GateStatus.QUEUED:
            return run, True
        if run.status == GateStatus.RUNNING:
            return run, False
        return run, run.github_check_published_at is None

    if run.status == GateStatus.QUEUED:
        updated = await update_github_run_conditional(
            {
                "gate_id": run.gate_id,
                "status": GateStatus.QUEUED.value,
                "idempotency_key": run.idempotency_key,
            },
            {
                "$set": github_reset_set_fields(
                    inputs, run.github_reevaluation_count
                )
            },
        )
        if updated is None:
            return None
        return updated, True

    if run.status == GateStatus.RUNNING:
        updated = await update_github_run_conditional(
            {
                "gate_id": run.gate_id,
                "status": GateStatus.RUNNING.value,
                "$or": [
                    {"github_pending": None},
                    {"github_pending.event_at": {"$lte": event_at}},
                ],
            },
            {"$set": {"github_pending": _pending_snapshot(inputs)}},
        )
        if updated is None:
            return None
        return updated, False

    updated = await update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "status": run.status.value,
            "completed_at": run.completed_at,
            "idempotency_key": run.idempotency_key,
        },
        {"$set": github_reset_set_fields(inputs, 0)},
    )
    if updated is None:
        return None
    return updated, True


async def create_github_run(
    *,
    project: Project,
    config: GitHubGateConfig,
    base_sha: str,
    head_sha: str,
    pr_number: int,
    repository_full_name: str,
    installation_id: int,
    event_at,
) -> tuple[GateRun, bool]:
    """Create or re-evaluate the single run for a GitHub check context."""
    event_at = ensure_utc(event_at)
    check_name = config.check_name
    canonical_full_name = repository_full_name.strip().lower()
    natural_key = {
        "trigger": GITHUB_TRIGGER,
        "github_repository_full_name": canonical_full_name,
        "head_sha": head_sha,
        "github_check_name": check_name,
    }

    repository = project.repository
    payload = GateRequest(
        repository_url=repository.url,
        base_sha=base_sha,
        head_sha=head_sha,
        policy=config.policy,
        force=False,
    )

    existing = await GateRun.find_one(natural_key)
    if existing is None:
        inputs = build_github_evaluation_inputs(
            repository_url=payload.repository_url,
            base_sha=payload.base_sha,
            head_sha=payload.head_sha,
            policy=payload.policy,
            check_name=check_name,
            installation_id=installation_id,
            pr_number=pr_number,
            event_at=event_at,
        )
        run = GateRun(
            gate_id=str(uuid.uuid4()),
            project_id=str(project.id),
            repository_url=normalize_repository_url(payload.repository_url),
            base_sha=payload.base_sha,
            head_sha=payload.head_sha,
            profile_version=PROFILE_VERSION,
            policy=payload.policy,
            policy_hash=inputs["policy_hash"],
            idempotency_key=inputs["idempotency_key"],
            created_by=GITHUB_SYSTEM_ACTOR,
            trigger=GITHUB_TRIGGER,
            policy_source=GITHUB_POLICY_SOURCE,
            idempotency_version=IDEMPOTENCY_VERSION,
            github_installation_id=installation_id,
            github_pr_number=pr_number,
            github_repository_full_name=canonical_full_name,
            github_check_name=check_name,
            github_event_at=event_at,
            github_check_run_id=None,
            github_check_published_at=None,
            github_pending=None,
            github_reevaluation_count=0,
        )
        try:
            await run.insert()
        except DuplicateKeyError:
            existing = await GateRun.find_one(natural_key)
            if existing is None:
                logger.error(
                    "GitHub gate run hit an unexplained duplicate key: %s",
                    canonical_full_name,
                )
                raise GateError(
                    "Gate run creation collided with a different run"
                ) from None
        else:
            logger.info(
                "GitHub gate run created: gate_id=%s repository=%s head_sha=%s",
                run.gate_id,
                canonical_full_name,
                run.head_sha,
            )
            return run, True

    for _attempt in range(2):
        result = await _apply_github_event(
            existing,
            base_sha=base_sha,
            head_sha=head_sha,
            policy=config.policy,
            pr_number=pr_number,
            installation_id=installation_id,
            event_at=event_at,
        )
        if result is not None:
            return result
        existing = await GateRun.find_one(natural_key)
        if existing is None:
            raise GateError(
                "Gate run disappeared during re-evaluation"
            )

    return existing, existing.status == GateStatus.QUEUED


async def get_run_for_user(gate_id: str, user_id: str) -> GateRun:
    """Return a visible run or raise GateNotFound.

    Visibility is the creator or a project member with ``scan`` permission.
    Missing and unauthorized runs deliberately share the same error so gate
    existence is not disclosed.
    """
    run = await GateRun.find_one({"gate_id": gate_id})
    if run is None:
        raise GateNotFound(gate_id)

    try:
        project = await Project.get(run.project_id)
    except Exception:
        project = None
    if project is None:
        # The project was deleted; keep the run visible to its creator.
        if run.created_by == user_id:
            return run
        raise GateNotFound(gate_id)
    if await project_service.user_has_permission(project, user_id, "scan"):
        return run
    raise GateNotFound(gate_id)


def _same_clone_origin(first: str, second: str) -> bool:
    """Return True when two URLs share scheme, host, and port."""
    first_parsed = urlparse(first)
    second_parsed = urlparse(second)
    first_host = (first_parsed.hostname or "").lower()
    second_host = (second_parsed.hostname or "").lower()
    try:
        first_port = first_parsed.port
        second_port = second_parsed.port
    except ValueError:
        return False
    return bool(first_host) and (
        first_host == second_host
        and first_parsed.scheme.lower() == second_parsed.scheme.lower()
        and first_port == second_port
    )


def _clone_token_for(
    head_url: Optional[str],
    base_url: str,
    token: Optional[str],
) -> Optional[str]:
    """Only send the project token to a head repository on the same origin."""
    if not token:
        return None
    if not head_url:
        return token
    if not _same_clone_origin(head_url, base_url):
        return None
    return token


def _status_for_decision(decision: GateDecision) -> GateStatus:
    if decision == GateDecision.PASS:
        return GateStatus.PASSED
    if decision == GateDecision.FAIL:
        return GateStatus.FAILED
    return GateStatus.ERROR


def _dedupe_errors(errors: list[str]) -> list[str]:
    return list(dict.fromkeys(errors))


async def _github_installation_token(run: GateRun) -> str:
    """Resolve an installation token for a GitHub run before any clone."""
    if (
        run.github_installation_id is None
        or run.github_pr_number is None
        or not run.github_repository_full_name
    ):
        raise RepoCloneError(
            "GitHub run is missing its installation or pull request"
        )

    parsed = urlparse(run.repository_url)
    if (
        parsed.scheme.lower() != "https"
        or (parsed.hostname or "").lower()
        != settings.github_host.lower()
    ):
        raise RepoCloneError(
            "GitHub run repository URL is not HTTPS on the configured "
            "GitHub host"
        )

    installation = await GitHubInstallation.find_one(
        {"installation_id": run.github_installation_id}
    )
    if installation is None or installation.suspended_at is not None:
        raise RepoCloneError("GitHub App installation is unavailable")

    try:
        return await github_app_client.get_installation_token(
            run.github_installation_id
        )
    except GitHubAppError as exc:
        raise RepoCloneError(exc.safe_message) from exc


async def _save_github_terminal(
    run: GateRun, execution_token: str
) -> Optional[GateRun]:
    """Save a terminal result only when this task still owns the claim."""
    return await update_github_run_conditional(
        {
            "gate_id": run.gate_id,
            "trigger": GITHUB_TRIGGER,
            "status": GateStatus.RUNNING.value,
            "execution_token": execution_token,
        },
        {
            "$set": {
                "status": run.status.value,
                "decision": (
                    run.decision.value if run.decision is not None else None
                ),
                "reason": run.reason,
                "new_findings": [
                    finding.model_dump(mode="json")
                    for finding in run.new_findings
                ],
                "scanner_errors": list(run.scanner_errors),
                "scanners_used": list(run.scanners_used),
                "changed_files_count": run.changed_files_count,
                "base_findings_count": run.base_findings_count,
                "head_findings_count": run.head_findings_count,
                "ignored_findings_count": run.ignored_findings_count,
                "completed_at": run.completed_at,
                "duration_seconds": run.duration_seconds,
                "error_message": run.error_message,
                "execution_token": None,
                "github_publish_token": None,
                "github_publish_claimed_at": None,
            }
        },
    )


async def execute_gate_run(
    gate_id: str, execution_token: Optional[str] = None
) -> None:
    """Execute a persisted gate run and store its terminal state.

    GitHub runs require the execution token issued by the background claim.
    API runs keep the v1 behavior and use the project token.
    """
    run = await GateRun.find_one({"gate_id": gate_id})
    if run is None:
        logger.error("Gate run not found for execution: %s", gate_id)
        return

    github_execution = run.trigger == GITHUB_TRIGGER
    if github_execution:
        if (
            execution_token is None
            or run.status != GateStatus.RUNNING
            or run.execution_token != execution_token
        ):
            logger.warning(
                "Discarding gate execution without the active claim: "
                "gate_id=%s",
                gate_id,
            )
            return
    else:
        run.status = GateStatus.RUNNING
        run.started_at = utc_now()
        await run.save()

    logger.info(
        "Gate run started: gate_id=%s base_sha=%s head_sha=%s",
        run.gate_id,
        run.base_sha,
        run.head_sha,
    )

    cloner = GitRepoCloner()
    base_path: Optional[str] = None
    head_path: Optional[str] = None

    try:
        try:
            if github_execution:
                token = await _github_installation_token(run)
            else:
                try:
                    project = await Project.get(run.project_id)
                except Exception:
                    project = None
                token = None
                if project is not None:
                    resolved = await resolve_project_write_credential(project)
                    token = resolved.token

            base_url = run.repository_url
            head_url = run.head_repository_url or base_url

            base_clone = await cloner.clone_repository(
                base_url,
                commit_hash=run.base_sha,
                token=token,
                follow_redirects=False,
            )
            base_path = base_clone["local_path"]

            if github_execution:
                head_clone = await cloner.clone_repository(
                    base_url,
                    fetch_ref=f"pull/{run.github_pr_number}/head",
                    token=token,
                    follow_redirects=False,
                )
                if head_clone.get("commit_hash") != run.head_sha:
                    raise RepoCloneError(
                        "PR head ref does not match the webhook SHA"
                    )
            else:
                head_clone = await cloner.clone_repository(
                    head_url,
                    commit_hash=run.head_sha,
                    token=_clone_token_for(head_url, base_url, token),
                    follow_redirects=False,
                )
            head_path = head_clone["local_path"]

            changed_files = detect_changed_files(base_path, head_path)
            base_scan = await run_gate_scan(base_path, include_paths=changed_files)
            # A pull request must not be able to suppress its own findings. The
            # head scan therefore uses the base commit's suppression file.
            head_scan = await run_gate_scan(
                head_path,
                suppression_root=base_path,
                include_paths=changed_files,
            )

            comparison = compare_findings(
                base_scan.findings,
                base_scan.scan_root or base_path,
                head_scan.findings,
                head_scan.scan_root or head_path,
                changed_files,
            )
            scanner_errors = _dedupe_errors(
                base_scan.scanner_errors + head_scan.scanner_errors
            )
            scanners_used = sorted(
                set(base_scan.scanners_used + head_scan.scanners_used)
            )

            decision, reason = evaluate_policy(
                comparison.new_findings,
                scanner_errors,
                run.policy,
            )

            run.new_findings = comparison.new_findings
            run.scanner_errors = scanner_errors
            run.scanners_used = scanners_used
            run.changed_files_count = len(changed_files)
            run.base_findings_count = len(base_scan.findings)
            run.head_findings_count = len(head_scan.findings)
            run.ignored_findings_count = comparison.ignored_findings
            run.decision = decision
            run.reason = reason
            run.status = _status_for_decision(decision)
            run.error_message = reason if decision == GateDecision.ERROR else None
        except Exception as exc:
            safe_error = scrub_text(str(exc), limit=1000) or type(exc).__name__
            logger.error("Gate run %s failed: %s", gate_id, safe_error)
            run.status = GateStatus.ERROR
            run.decision = GateDecision.ERROR
            run.reason = "Gate execution failed"
            run.error_message = safe_error
    finally:
        if base_path:
            await cloner.cleanup_repository(base_path)
        if head_path:
            await cloner.cleanup_repository(head_path)

    run.completed_at = utc_now()
    if run.started_at:
        run.duration_seconds = (
            run.completed_at - ensure_utc(run.started_at)
        ).total_seconds()

    try:
        if github_execution:
            saved = await _save_github_terminal(run, execution_token)
            if saved is None:
                logger.warning(
                    "Discarding superseded gate result: gate_id=%s",
                    gate_id,
                )
                return
        else:
            await run.save()
    except Exception as exc:
        logger.error(
            "Gate terminal save failed: gate_id=%s error=%s",
            gate_id,
            scrub_text(str(exc), limit=300) or type(exc).__name__,
        )
        return

    logger.info(
        "Gate run completed: gate_id=%s status=%s new_findings=%d duration=%.2fs",
        run.gate_id,
        run.status,
        len(run.new_findings),
        run.duration_seconds or 0.0,
    )
