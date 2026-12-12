"""API and persistence models for the ONYX PR security gate."""
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

from beanie import Document
from pydantic import BaseModel, Field, field_validator, model_validator
from pymongo import IndexModel

from models.base import SeverityLevel
from utils.datetime_utils import utc_now
from utils.url_redaction import has_embedded_credentials

GATE_PROFILE_VERSION = "gate-v1"


class GateStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"


class GateDecision(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    ERROR = "error"


DEFAULT_FAIL_ON_NEW = (SeverityLevel.CRITICAL, SeverityLevel.HIGH)
DEFAULT_WARN_ON_NEW = (SeverityLevel.MEDIUM, SeverityLevel.LOW, SeverityLevel.INFO)


def cleared_result_fields() -> Dict[str, object]:
    """Fields cleared when a run is reset or superseded before a new scan."""
    return {
        "decision": None,
        "reason": "",
        "new_findings": [],
        "scanner_errors": [],
        "scanners_used": [],
        "changed_files_count": 0,
        "base_findings_count": 0,
        "head_findings_count": 0,
        "ignored_findings_count": 0,
        "started_at": None,
        "completed_at": None,
        "duration_seconds": None,
        "error_message": None,
        "github_check_published_at": None,
        "github_pending": None,
        "github_publish_token": None,
        "github_publish_claimed_at": None,
        "execution_token": None,
    }


class GatePolicy(BaseModel):
    """Effective gate policy. A severity in both lists is treated as failing."""
    fail_on_new: List[SeverityLevel] = Field(
        default_factory=lambda: list(DEFAULT_FAIL_ON_NEW)
    )
    warn_on_new: List[SeverityLevel] = Field(
        default_factory=lambda: list(DEFAULT_WARN_ON_NEW)
    )
    fail_on_scan_error: bool = True

    @field_validator("fail_on_new", "warn_on_new")
    @classmethod
    def _dedupe_preserving_order(cls, value: List[SeverityLevel]) -> List[SeverityLevel]:
        seen = set()
        result = []
        for severity in value:
            if severity not in seen:
                seen.add(severity)
                result.append(severity)
        return result


class GateFinding(BaseModel):
    """A finding reported by the gate, scoped to a changed file."""
    rule_id: str
    title: str
    description: str = ""
    severity: SeverityLevel
    source: str
    file: str
    line: int = Field(default=0, ge=0)


class GitHubPendingEvaluation(BaseModel):
    """A newer event recorded while a GitHub evaluation is running."""

    base_sha: str
    policy: GatePolicy
    installation_id: int
    pr_number: int
    event_at: datetime


class GateSummary(BaseModel):
    new_total: int = 0
    new_by_severity: Dict[str, int] = Field(
        default_factory=lambda: {severity.value: 0 for severity in SeverityLevel}
    )
    changed_files: int = 0
    base_findings: int = 0
    head_findings: int = 0
    ignored_findings: int = 0


class GateRequest(BaseModel):
    repository_url: str
    head_repository_url: Optional[str] = None
    base_sha: str
    head_sha: str
    policy: GatePolicy = Field(default_factory=GatePolicy)
    force: bool = False

    @field_validator("repository_url", "head_repository_url")
    @classmethod
    def _validate_repository_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Repository URL is required")
        if has_embedded_credentials(value):
            raise ValueError("Repository URL must not embed credentials")
        return value

    @field_validator("base_sha", "head_sha")
    @classmethod
    def _validate_full_sha(cls, value: str) -> str:
        value = (value or "").strip()
        if (
            len(value) != 40
            or value != value.lower()
            or any(char not in "0123456789abcdef" for char in value)
        ):
            raise ValueError(
                "Commit SHA must be a full 40-character lowercase hexadecimal value"
            )
        return value

    @model_validator(mode="after")
    def _require_distinct_commits(self):
        if self.base_sha == self.head_sha:
            raise ValueError("base_sha and head_sha must be different commits")
        return self


class GateResponse(BaseModel):
    gate_id: str
    status: GateStatus
    decision: Optional[GateDecision] = None
    reason: str = ""
    summary: GateSummary = Field(default_factory=GateSummary)
    new_findings: List[GateFinding] = Field(default_factory=list)
    policy: GatePolicy
    scanner_errors: List[str] = Field(default_factory=list)
    scanners_used: List[str] = Field(default_factory=list)
    repository_url: str
    head_repository_url: Optional[str] = None
    base_sha: str
    head_sha: str
    profile_version: str
    created_at: datetime
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    reused: bool = False
    trigger: str = "api"
    policy_source: str = "request"
    github_pr_number: Optional[int] = None
    github_check_run_id: Optional[int] = None


class GateRun(Document):
    """Persisted gate execution."""
    gate_id: str
    project_id: str
    repository_url: str
    head_repository_url: Optional[str] = None
    base_sha: str
    head_sha: str
    profile_version: str = GATE_PROFILE_VERSION
    policy: GatePolicy = Field(default_factory=GatePolicy)
    policy_hash: str
    idempotency_key: str
    status: GateStatus = GateStatus.QUEUED
    decision: Optional[GateDecision] = None
    reason: str = ""
    new_findings: List[GateFinding] = Field(default_factory=list)
    scanner_errors: List[str] = Field(default_factory=list)
    scanners_used: List[str] = Field(default_factory=list)
    changed_files_count: int = 0
    base_findings_count: int = 0
    head_findings_count: int = 0
    ignored_findings_count: int = 0
    created_by: str
    created_at: datetime = Field(default_factory=utc_now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_seconds: Optional[float] = None
    error_message: Optional[str] = None
    trigger: str = "api"
    policy_source: str = "request"
    idempotency_version: int = 1
    github_installation_id: Optional[int] = None
    github_check_run_id: Optional[int] = None
    github_check_name: Optional[str] = None
    github_check_published_at: Optional[datetime] = None
    github_pr_number: Optional[int] = None
    github_repository_full_name: Optional[str] = None
    github_event_at: Optional[datetime] = None
    github_pending: Optional[GitHubPendingEvaluation] = None
    github_reevaluation_count: int = 0
    execution_token: Optional[str] = None
    github_publish_token: Optional[str] = None
    github_publish_claimed_at: Optional[datetime] = None

    class Settings:
        name = "gate_runs"
        indexes = [
            IndexModel([("gate_id", 1)], unique=True),
            IndexModel([("idempotency_key", 1)], unique=True),
            IndexModel([("repository_url", 1), ("head_sha", 1)]),
            IndexModel([("created_at", -1)]),
            IndexModel(
                [("github_repository_full_name", 1), ("github_pr_number", 1)]
            ),
            IndexModel(
                [
                    ("github_repository_full_name", 1),
                    ("head_sha", 1),
                    ("github_check_name", 1),
                ],
                unique=True,
                partialFilterExpression={"trigger": "github_app"},
            ),
            IndexModel([("github_check_run_id", 1)]),
            IndexModel(
                [
                    ("trigger", 1),
                    ("github_check_published_at", 1),
                    ("completed_at", 1),
                ]
            ),
            IndexModel([("status", 1), ("created_at", 1)]),
            IndexModel([("status", 1), ("started_at", 1)]),
        ]

    def new_findings_by_severity(self) -> Dict[str, int]:
        counts = {severity.value: 0 for severity in SeverityLevel}
        for finding in self.new_findings:
            severity = finding.severity
            key = severity.value if isinstance(severity, SeverityLevel) else str(severity)
            counts[key] = counts.get(key, 0) + 1
        return counts

    def to_response(self, reused: bool = False) -> GateResponse:
        return GateResponse(
            gate_id=self.gate_id,
            status=self.status,
            decision=self.decision,
            reason=self.reason,
            summary=GateSummary(
                new_total=len(self.new_findings),
                new_by_severity=self.new_findings_by_severity(),
                changed_files=self.changed_files_count,
                base_findings=self.base_findings_count,
                head_findings=self.head_findings_count,
                ignored_findings=self.ignored_findings_count,
            ),
            new_findings=list(self.new_findings),
            policy=self.policy,
            scanner_errors=list(self.scanner_errors),
            scanners_used=list(self.scanners_used),
            repository_url=self.repository_url,
            head_repository_url=self.head_repository_url,
            base_sha=self.base_sha,
            head_sha=self.head_sha,
            profile_version=self.profile_version,
            created_at=self.created_at,
            completed_at=self.completed_at,
            error_message=self.error_message,
            trigger=self.trigger,
            policy_source=self.policy_source,
            github_pr_number=self.github_pr_number,
            github_check_run_id=self.github_check_run_id,
            reused=reused,
        )
