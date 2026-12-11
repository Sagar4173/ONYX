"""Project resolution, idempotency, and orchestration for the PR gate."""
import hashlib
import logging
import uuid
from typing import Optional
from urllib.parse import urlparse

from pymongo.errors import DuplicateKeyError

from models.gate import (
    GATE_PROFILE_VERSION,
    GateDecision,
    GateRequest,
    GateRun,
    GateStatus,
)
from models.project import Project
from services.gate.diff import detect_changed_files
from services.gate.matching import compare_findings
from services.gate.policy import compute_policy_hash, evaluate_policy
from services.gate.scanner import run_gate_scan
from services.infrastructure.project_service import ProjectService
from utils.datetime_utils import ensure_utc, utc_now
from utils.repo_clone import GitRepoCloner, RepoCloneError, validate_repo_url
from utils.scrub import scrub_text

logger = logging.getLogger(__name__)

PROFILE_VERSION = GATE_PROFILE_VERSION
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
    head_sha: str,
    policy_hash: str,
) -> str:
    canonical = "|".join(
        (
            normalize_repository_url(repository_url),
            head_sha,
            PROFILE_VERSION,
            policy_hash,
        )
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _should_reset(existing: GateRun, payload: GateRequest) -> bool:
    """A queued/running run is never reset: it may be executing right now."""
    terminal = {
        GateStatus.PASSED,
        GateStatus.FAILED,
        GateStatus.ERROR,
    }
    if existing.status not in terminal:
        return False
    if payload.force:
        return True
    if existing.status == GateStatus.ERROR:
        return True
    return existing.base_sha != payload.base_sha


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

    policy_hash = compute_policy_hash(payload.policy)
    key = build_idempotency_key(payload.repository_url, payload.head_sha, policy_hash)

    existing = await GateRun.find_one({"idempotency_key": key})
    if existing is not None:
        if _should_reset(existing, payload):
            _reset_run(existing, payload)
            await existing.save()
            logger.info(
                "Gate run reset: gate_id=%s head_sha=%s base_sha=%s",
                existing.gate_id,
                existing.head_sha,
                existing.base_sha,
            )
            return existing, False
        logger.info(
            "Gate run reused: gate_id=%s status=%s",
            existing.gate_id,
            existing.status,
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


async def execute_gate_run(gate_id: str) -> None:
    """Execute a persisted gate run and store its terminal state."""
    run = await GateRun.find_one({"gate_id": gate_id})
    if run is None:
        logger.error("Gate run not found for execution: %s", gate_id)
        return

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
            project = await Project.get(run.project_id)
        except Exception:
            project = None
        token = project.repository.access_token if project is not None else None

        base_url = run.repository_url
        head_url = run.head_repository_url or base_url

        base_clone = await cloner.clone_repository(
            base_url,
            commit_hash=run.base_sha,
            token=token,
            follow_redirects=False,
        )
        base_path = base_clone["local_path"]

        head_clone = await cloner.clone_repository(
            head_url,
            commit_hash=run.head_sha,
            token=_clone_token_for(head_url, base_url, token),
            follow_redirects=False,
        )
        head_path = head_clone["local_path"]

        changed_files = detect_changed_files(base_path, head_path)
        base_scan = await run_gate_scan(base_path)
        # A pull request must not be able to suppress its own findings. The
        # head scan therefore uses the base commit's suppression file.
        head_scan = await run_gate_scan(
            head_path, suppression_root=base_path
        )

        comparison = compare_findings(
            base_scan.findings,
            base_path,
            head_scan.findings,
            head_path,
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
        await run.save()
        logger.info(
            "Gate run completed: gate_id=%s status=%s new_findings=%d duration=%.2fs",
            run.gate_id,
            run.status,
            len(run.new_findings),
            run.duration_seconds or 0.0,
        )
