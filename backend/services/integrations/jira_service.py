"""Database-backed Jira connection and issue-link operations."""

import hashlib
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote, urlsplit

from pymongo.errors import DuplicateKeyError

from models.integration import JiraConnection, JiraIssueLink
from services.infrastructure.encryption_service import encryption_service
from utils.datetime_utils import ensure_utc

from .jira_url import normalize_jira_site

logger = logging.getLogger(__name__)

_PROJECT_KEY = re.compile(r"^[A-Z][A-Z0-9_]{0,9}$")
_ISSUE_TYPE = re.compile(r"^[A-Za-z][A-Za-z0-9 _-]{0,49}$")
MAX_SUMMARY_LENGTH = 255
MAX_DESCRIPTION_LENGTH = 30_000
PENDING_LINK_STATUS = "pending"
COMPLETED_LINK_STATUS = "created"
PENDING_LINK_TTL = timedelta(minutes=2)


class JiraValidationError(ValueError):
    """Raised when a Jira connection or issue request is invalid."""


class JiraIssueInProgressError(Exception):
    """Raised when another request is already creating the linked issue."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def request_marker(user_id: str, scan_id: str, finding_id: str) -> str:
    """Return the deterministic Jira label used to reconcile retries.

    The marker contains only a truncated SHA-256 digest, so it does not expose
    the user ID, scan ID, or finding ID inside Jira.
    """
    digest = hashlib.sha256(
        f"onyx-jira:{user_id}:{scan_id}:{finding_id}".encode("utf-8")
    ).hexdigest()
    return f"onyx-{digest[:32]}"


def _origin(url: str) -> Tuple[str, str, int]:
    """Return a comparable scheme/host/port tuple for a stored site URL."""
    try:
        split = urlsplit(url)
    except ValueError:
        return "", "", 0
    return split.scheme.lower(), (split.hostname or "").lower(), split.port or 443


def _value(item: Any, name: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        value = item.get(name, default)
    else:
        value = getattr(item, name, default)
    if hasattr(value, "value"):
        value = value.value
    return value


def normalise_project_key(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    key = str(value).strip().upper()
    if not key:
        return None
    if not _PROJECT_KEY.match(key):
        raise JiraValidationError(
            "Project key must start with a letter and contain at most 10 "
            "uppercase letters, digits, or underscores"
        )
    return key


def normalise_issue_type(value: Optional[str]) -> str:
    issue_type = str(value or "Task").strip()
    if not _ISSUE_TYPE.match(issue_type):
        raise JiraValidationError("Issue type is invalid")
    return issue_type


def _normalise_email(value: str) -> str:
    email = str(value or "").strip()
    local, separator, domain = email.partition("@")
    if not separator or not local or "." not in domain:
        raise JiraValidationError("A valid Jira account email is required")
    return email


def _findings(report: Any) -> Iterable[Any]:
    for finding in getattr(report, "findings", None) or []:
        yield finding
    for result in getattr(report, "scan_results", None) or []:
        if isinstance(result, dict):
            nested = result.get("findings") or []
        else:
            nested = getattr(result, "findings", None) or []
        for finding in nested:
            yield finding


def build_summary(finding: Any, override: Optional[str] = None) -> str:
    """Build a Jira summary, capped at Jira's 255-character limit."""
    if override:
        return str(override)[:MAX_SUMMARY_LENGTH]
    severity = str(_value(finding, "severity", "") or "INFO").upper()
    title = str(_value(finding, "title", "") or "Security finding")
    return f"[{severity}] {title}"[:MAX_SUMMARY_LENGTH]


class JiraConnectionService:
    async def get_for_user(self, user_id: str) -> Optional[JiraConnection]:
        return await JiraConnection.find_one({"user_id": user_id})

    async def save_for_user(
        self,
        user_id: str,
        site_url: str,
        email: str,
        api_token: Optional[str],
        default_project_key: Optional[str] = None,
        default_issue_type: str = "Task",
    ) -> JiraConnection:
        normalized_site = normalize_jira_site(site_url)
        normalized_email = _normalise_email(email)
        project_key = normalise_project_key(default_project_key)
        issue_type = normalise_issue_type(default_issue_type)
        if api_token is not None:
            api_token = api_token.strip() or None

        existing = await self.get_for_user(user_id)
        if existing is not None:
            origin_changed = _origin(existing.site_url) != _origin(normalized_site)
            if origin_changed and not api_token:
                raise JiraValidationError(
                    "Re-enter the Jira API token when changing the Jira site"
                )

            encrypted = (
                encryption_service.encrypt(api_token)
                if api_token
                else existing.api_token_encrypted
            )
            self._apply(
                existing,
                site_url=normalized_site,
                email=normalized_email,
                api_token_encrypted=encrypted,
                default_project_key=project_key,
                default_issue_type=issue_type,
                reset_verification=(
                    origin_changed
                    or existing.email != normalized_email
                    or api_token is not None
                ),
            )
            await existing.save()
            return existing

        if not api_token:
            raise JiraValidationError(
                "A Jira API token is required the first time you connect"
            )
        encrypted = encryption_service.encrypt(api_token)

        connection = JiraConnection.model_construct(
            id=None,
            revision_id=None,
            user_id=user_id,
            site_url=normalized_site,
            email=normalized_email,
            api_token_encrypted=encrypted,
            default_project_key=project_key,
            default_issue_type=issue_type,
            created_at=_utcnow(),
            updated_at=_utcnow(),
            last_verified_at=None,
            last_verified_status=None,
        )
        try:
            await connection.insert()
            return connection
        except DuplicateKeyError:
            # A concurrent first save created the connection. Update it instead
            # of returning a 500.
            existing = await self.get_for_user(user_id)
            if existing is None:
                raise
            self._apply(
                existing,
                site_url=normalized_site,
                email=normalized_email,
                api_token_encrypted=encrypted,
                default_project_key=project_key,
                default_issue_type=issue_type,
                reset_verification=True,
            )
            await existing.save()
            return existing

    @staticmethod
    def _apply(
        connection: JiraConnection,
        *,
        site_url: str,
        email: str,
        api_token_encrypted: str,
        default_project_key: Optional[str],
        default_issue_type: str,
        reset_verification: bool,
    ) -> None:
        connection.site_url = site_url
        connection.email = email
        connection.api_token_encrypted = api_token_encrypted
        connection.default_project_key = default_project_key
        connection.default_issue_type = default_issue_type
        connection.updated_at = _utcnow()
        if reset_verification:
            connection.last_verified_at = None
            connection.last_verified_status = None

    async def delete_for_user(self, user_id: str) -> bool:
        connection = await self.get_for_user(user_id)
        if connection is None:
            return False
        await connection.delete()
        return True

    def token(self, connection: JiraConnection) -> str:
        return encryption_service.decrypt(connection.api_token_encrypted)

    async def record_verification(
        self,
        connection: JiraConnection,
        status: str,
    ) -> None:
        verified_at = _utcnow()
        # A targeted update never upserts, so a connection deleted while a test
        # is in flight cannot be resurrected with its encrypted token.
        await JiraConnection.find_one(
            {"_id": connection.id, "user_id": connection.user_id}
        ).update(
            {
                "$set": {
                    "last_verified_at": verified_at,
                    "last_verified_status": status,
                }
            }
        )
        connection.last_verified_at = verified_at
        connection.last_verified_status = status

    def describe(self, connection: JiraConnection) -> Dict[str, Any]:
        return {
            "connected": True,
            "site_url": connection.site_url,
            "email": connection.email,
            "token_hint": "********",
            "default_project_key": connection.default_project_key,
            "default_issue_type": connection.default_issue_type,
            "last_verified_at": (
                ensure_utc(connection.last_verified_at).isoformat()
                if connection.last_verified_at
                else None
            ),
            "last_verified_status": connection.last_verified_status,
        }


class JiraIssueService:
    @staticmethod
    def find_finding(report: Any, finding_id: str) -> Optional[Any]:
        for finding in _findings(report):
            value = _value(finding, "id")
            if value is not None and str(value) == str(finding_id):
                return finding
        return None

    @staticmethod
    def build_description(report: Any, finding: Any) -> str:
        location = str(_value(finding, "file_path", "") or "")
        line_start = _value(finding, "line_start")
        line_end = _value(finding, "line_end")
        if location and line_start:
            location = f"{location}:{line_start}"
            if line_end and line_end != line_start:
                location = f"{location}-{line_end}"

        lines: List[str] = [
            "ONYX security finding",
            "=====================",
            f"Title: {_value(finding, 'title', '') or ''}",
            f"Severity: {str(_value(finding, 'severity', '') or '').upper()}",
            f"Scanner: {_value(finding, 'scanner', '') or ''}",
            f"Rule: {_value(finding, 'rule_id', '') or ''}",
        ]
        if location:
            lines.append(f"Location: {location}")
        for label, key in (
            ("CWE", "cwe_id"),
            ("CVE", "cve_id"),
            ("OWASP", "owasp_category"),
        ):
            value = _value(finding, key)
            if value:
                lines.append(f"{label}: {value}")

        scan_id = _value(report, "scan_id")
        if scan_id:
            lines.append(f"Scan: {scan_id}")

        git_metadata = _value(report, "git_metadata")
        if git_metadata:
            repository = _value(git_metadata, "repository_url")
            branch = _value(git_metadata, "branch")
            commit = _value(git_metadata, "commit_hash")
            if repository:
                lines.append(f"Repository: {repository}")
            if branch:
                lines.append(f"Branch: {branch}")
            if commit:
                lines.append(f"Commit: {commit}")

        description = _value(finding, "description")
        if description:
            lines.extend(["", "Description", "-----------", str(description)])

        remediation = _value(finding, "remediation")
        if remediation:
            lines.extend(["", "Remediation", "-----------", str(remediation)])

        references = _value(finding, "references") or []
        if references:
            lines.extend(["", "References", "----------"])
            lines.extend(str(reference) for reference in references)

        return "\n".join(lines)[:MAX_DESCRIPTION_LENGTH]

    async def existing_link(
        self,
        user_id: str,
        scan_id: str,
        finding_id: str,
    ) -> Optional[JiraIssueLink]:
        return await JiraIssueLink.find_one(
            {
                "user_id": user_id,
                "provider": "jira",
                "scan_id": str(scan_id),
                "finding_id": str(finding_id),
            }
        )

    async def list_links(
        self,
        user_id: str,
        scan_id: str,
        finding_id: str,
    ) -> List[JiraIssueLink]:
        return await (
            JiraIssueLink.find(
                {
                    "user_id": user_id,
                    "provider": "jira",
                    "scan_id": str(scan_id),
                    "finding_id": str(finding_id),
                    "status": {"$ne": PENDING_LINK_STATUS},
                }
            )
            .sort("-created_at")
            .to_list()
        )

    async def begin_issue(
        self,
        *,
        user_id: str,
        scan_id: str,
        finding_id: str,
        project_key: str,
    ) -> Tuple[JiraIssueLink, bool]:
        """Atomically claim the per-finding issue slot.

        Returns ``(link, claimed)``. ``claimed`` is True only for the caller that
        inserted the pending reservation and may call Jira. When a completed
        link already exists, it is returned with ``claimed`` False.
        """
        for _ in range(2):
            now = _utcnow()
            claim = JiraIssueLink.model_construct(
                id=None,
                revision_id=None,
                user_id=user_id,
                provider="jira",
                scan_id=str(scan_id),
                finding_id=str(finding_id),
                project_key=project_key,
                issue_key=None,
                issue_url=None,
                status=PENDING_LINK_STATUS,
                created_at=now,
                pending_expires_at=now + PENDING_LINK_TTL,
            )
            try:
                await claim.insert()
                return claim, True
            except DuplicateKeyError:
                existing = await self.existing_link(user_id, scan_id, finding_id)
                if existing is None:
                    continue
                if (
                    getattr(existing, "status", COMPLETED_LINK_STATUS)
                    != PENDING_LINK_STATUS
                ):
                    return existing, False

                expires_at = getattr(existing, "pending_expires_at", None)
                if expires_at is None:
                    created_at = getattr(existing, "created_at", None)
                    if created_at is not None:
                        expires_at = ensure_utc(created_at) + PENDING_LINK_TTL
                if expires_at is not None and ensure_utc(expires_at) <= _utcnow():
                    await existing.delete()
                    continue
                raise JiraIssueInProgressError(
                    "An earlier Jira issue attempt is still pending; "
                    "verify Jira before retrying"
                )

        raise JiraIssueInProgressError(
            "An earlier Jira issue attempt is still pending; "
            "verify Jira before retrying"
        )

    async def finish_issue(
        self,
        link: JiraIssueLink,
        *,
        issue_key: str,
        issue_url: str,
    ) -> Optional[JiraIssueLink]:
        """Atomically move a pending reservation to completed.

        Returns None when the reservation no longer exists or was already
        finalized (for example after the user disconnected). The targeted
        update never upserts, so it cannot resurrect a deleted link.
        """
        if link.id is None:
            return None
        result = await JiraIssueLink.find_one(
            {
                "_id": link.id,
                "user_id": link.user_id,
                "status": PENDING_LINK_STATUS,
            }
        ).update(
            {
                "$set": {
                    "issue_key": issue_key,
                    "issue_url": issue_url,
                    "status": COMPLETED_LINK_STATUS,
                    "pending_expires_at": None,
                }
            }
        )
        if result is None or getattr(result, "matched_count", 0) == 0:
            return None

        link.issue_key = issue_key
        link.issue_url = issue_url
        link.status = COMPLETED_LINK_STATUS
        link.pending_expires_at = None
        return link

    async def abandon_issue(self, link: JiraIssueLink) -> None:
        if getattr(link, "status", None) == PENDING_LINK_STATUS:
            await link.delete()

    async def delete_links_for_user(self, user_id: str) -> int:
        result = await JiraIssueLink.find({"user_id": user_id}).delete()
        return int(getattr(result, "deleted_count", 0) or 0)

    @staticmethod
    def jira_issue_url(site_url: str, issue_key: str) -> str:
        return f"{normalize_jira_site(site_url)}/browse/{quote(issue_key, safe='')}"
