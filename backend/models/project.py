"""
Project Management Models for ONYX Platform
Handles project creation, management, and organization
"""
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from beanie import Document
from pydantic import BaseModel, Field, field_validator, model_validator
from pymongo import IndexModel

from utils.dast_targets import normalize_dast_target_url, require_dast_authorization
from utils.scan_selection import (
    DAST_SCANNER_NAMES,
    HOST_AUDIT_SCANNER_NAMES,
    PROJECT_SCANNER_NAMES,
    REPOSITORY_SCAN_TYPES,
    ScanMode,
    default_scanners_for_mode,
    infer_scan_mode,
    normalize_scan_mode,
    resolve_canonical_scanner_selection,
    resolve_repository_scan_types,
)
from utils.url_redaction import has_embedded_credentials, strip_url_credentials

# Import shared enums from the single source of truth
from .base import ProjectCategory, ProjectPriority, ProjectStatus


class CredentialSource(str, Enum):
    """How a project repository credential is obtained."""

    NONE = "none"
    TOKEN = "token"
    GITHUB_CONNECTION = "github_connection"


def clean_custom_category(value: Optional[str]) -> Optional[str]:
    """Trim and collapse whitespace; reject empty, overlong, or control values."""
    if value is None:
        return None
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError(
            "Custom category must be 1-50 characters without control characters"
        )
    cleaned = " ".join(value.split())
    if not cleaned or len(cleaned) > 50:
        raise ValueError(
            "Custom category must be 1-50 characters without control characters"
        )
    return cleaned


class RepositoryConfig(BaseModel):
    """Repository configuration for project"""
    url: str = Field(..., description="Repository URL")
    branch: str = Field(default="main", description="Default branch to scan")
    access_token: Optional[str] = Field(default=None, description="Access token for private repos")
    credential_source: CredentialSource = CredentialSource.NONE
    scan_paths: List[str] = Field(default_factory=lambda: ["/"], description="Paths to scan")
    exclude_paths: List[str] = Field(default_factory=list, description="Paths to exclude")

    def effective_credential_source(self) -> CredentialSource:
        if self.credential_source != CredentialSource.NONE:
            return self.credential_source
        return CredentialSource.TOKEN if self.access_token else CredentialSource.NONE

    def has_saved_token(self) -> bool:
        return (
            self.effective_credential_source() == CredentialSource.TOKEN
            and bool(self.access_token)
        )
    
    class Config:
        json_schema_extra = {
            "example": {
                "url": "https://github.com/user/repo",
                "branch": "main",
                "access_token": "ghp_xxxxxxxxxxxx",
                "scan_paths": ["/src", "/api"],
                "exclude_paths": ["/tests", "/docs"]
            }
        }


class ScanConfiguration(BaseModel):
    """Scan configuration for project"""
    scan_mode: Optional[ScanMode] = Field(
        default=None,
        description="Scan mode: repository, live, or full_assessment",
    )
    enabled_scanners: List[str] = Field(
        default_factory=lambda: list(REPOSITORY_SCAN_TYPES),
        description="List of enabled security scanners"
    )
    scan_schedule: Optional[str] = Field(default=None, description="Cron schedule for automated scans")
    auto_scan_on_push: bool = Field(default=False, description="Auto-scan on repository push")
    scan_timeout_minutes: int = Field(
        default=60,
        ge=5,
        le=180,
        description="Scan timeout in minutes",
    )
    dast_target_url: Optional[str] = Field(
        default=None,
        max_length=2048,
        description="Target URL for DAST scanners (ZAP, Nuclei)",
    )
    dast_authorized: bool = Field(
        default=False,
        description=(
            "Explicit attestation that the user owns or is authorized to "
            "test the DAST target"
        ),
    )
    dast_authorized_by: Optional[str] = Field(
        default=None,
        description="User ID that recorded the DAST authorization attestation",
    )
    dast_authorized_at: Optional[datetime] = Field(
        default=None,
        description="When the DAST authorization attestation was recorded",
    )
    host_audit_enabled: bool = Field(
        default=False,
        description="Explicit opt-in for the Lynis host audit scanner",
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "enabled_scanners": ["sast", "secrets", "dependency"],
                "scan_schedule": "0 2 * * *",  # Daily at 2 AM
                "auto_scan_on_push": True,
                "scan_timeout_minutes": 120
            }
        }


class ProjectMember(BaseModel):
    """Project team member"""
    user_id: str = Field(..., description="User ID")
    email: str = Field(..., description="User email")
    role: str = Field(..., description="Project role")
    permissions: List[str] = Field(default_factory=list, description="Specific permissions")
    added_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    added_by: str = Field(..., description="User ID who added this member")
    
    class Config:
        json_schema_extra = {
            "example": {
                "user_id": "user123",
                "email": "developer@company.com",
                "role": "developer",
                "permissions": ["scan", "view_reports"],
                "added_by": "admin123"
            }
        }


class ProjectStats(BaseModel):
    """Project statistics"""
    total_scans: int = Field(default=0, description="Total number of scans")
    last_scan_date: Optional[datetime] = Field(default=None, description="Last scan date")
    last_scan_id: Optional[str] = Field(default=None, description="Scan ID of latest scan")
    last_scan_status: Optional[str] = Field(default=None, description="Status of latest scan")
    critical_vulnerabilities: int = Field(default=0, description="Current critical vulnerabilities")
    high_vulnerabilities: int = Field(default=0, description="Current high vulnerabilities")
    medium_vulnerabilities: int = Field(default=0, description="Current medium vulnerabilities")
    low_vulnerabilities: int = Field(default=0, description="Current low vulnerabilities")
    security_score: float = Field(default=0.0, description="Current security score")
    compliance_score: float = Field(default=0.0, description="Compliance score")
    sast_coverage: float = Field(default=0.0, ge=0, le=100, description="SAST scanner coverage %")
    secrets_coverage: float = Field(default=0.0, ge=0, le=100, description="Secrets scanner coverage %")
    deps_coverage: float = Field(default=0.0, ge=0, le=100, description="Dependency scanner coverage %")
    container_coverage: float = Field(default=0.0, ge=0, le=100, description="Container scanner coverage %")
    iac_coverage: float = Field(default=0.0, ge=0, le=100, description="IaC scanner coverage %")
    dast_coverage: float = Field(default=0.0, ge=0, le=100, description="DAST scanner coverage %")
    last_updated: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Project(Document):
    """Project document model"""
    # Basic Information
    name: str = Field(..., description="Project name")
    description: Optional[str] = Field(default=None, description="Project description")
    category: ProjectCategory = Field(default=ProjectCategory.OTHER, description="Project category")
    custom_category: Optional[str] = Field(default=None, description="Custom category when category is other")
    priority: ProjectPriority = Field(default=ProjectPriority.MEDIUM, description="Project priority")
    status: ProjectStatus = Field(default=ProjectStatus.ACTIVE, description="Project status")
    
    # Repository and Scanning Configuration
    repository: Optional[RepositoryConfig] = Field(
        default=None,
        description="Repository configuration (required for repository/full scans)",
    )
    scan_config: ScanConfiguration = Field(default_factory=ScanConfiguration, description="Scan configuration")
    
    # Team and Permissions
    owner_id: str = Field(..., description="Project owner user ID")
    team_members: List[ProjectMember] = Field(default_factory=list, description="Team members")
    
    # Metadata
    tags: List[str] = Field(default_factory=list, description="Project tags")
    custom_fields: Dict[str, Any] = Field(default_factory=dict, description="Custom fields")
    
    # Statistics and Analytics
    stats: ProjectStats = Field(default_factory=ProjectStats, description="Project statistics")
    
    # Timestamps
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_by: str = Field(..., description="User ID who created the project")
    updated_by: Optional[str] = Field(default=None, description="User ID who last updated the project")
    
    class Settings:
        name = "projects"
        indexes = [
            IndexModel([("name", 1), ("owner_id", 1)], unique=True),  # Unique project name per owner
            IndexModel([("owner_id", 1), ("status", 1)]),
            IndexModel([("category", 1), ("priority", 1)]),
            IndexModel([("created_at", -1)]),
            IndexModel([("repository.url", 1)]),
            "tags"  # Text index for tag search
        ]

    def update_stats(self, scan_results: Dict[str, Any]) -> None:
        """Update project statistics from scan results"""
        self.stats.total_scans += 1
        self.stats.last_scan_date = datetime.now(timezone.utc)
        if scan_results.get("scan_id"):
            self.stats.last_scan_id = str(scan_results["scan_id"])
        if scan_results.get("scan_status"):
            self.stats.last_scan_status = str(scan_results["scan_status"])
        
        # Update vulnerability counts
        severity_counts = scan_results.get("severity_distribution", {})
        self.stats.critical_vulnerabilities = severity_counts.get("critical", 0)
        self.stats.high_vulnerabilities = severity_counts.get("high", 0)
        self.stats.medium_vulnerabilities = severity_counts.get("medium", 0)
        self.stats.low_vulnerabilities = severity_counts.get("low", 0)
        
        # Update security score
        self.stats.security_score = scan_results.get("security_score", 0.0)
        self.stats.compliance_score = scan_results.get("compliance_score", 0.0)

        # Update scanner coverage (0-100 per stage)
        coverage = scan_results.get("coverage")
        if not isinstance(coverage, dict):
            coverage = {}
        self.stats.sast_coverage = float(coverage.get("sast", 0.0) or 0.0)
        self.stats.secrets_coverage = float(coverage.get("secrets", 0.0) or 0.0)
        self.stats.deps_coverage = float(coverage.get("deps", 0.0) or 0.0)
        self.stats.container_coverage = float(coverage.get("container", 0.0) or 0.0)
        self.stats.iac_coverage = float(coverage.get("iac", 0.0) or 0.0)
        self.stats.dast_coverage = float(coverage.get("dast", 0.0) or 0.0)
        self.stats.last_updated = datetime.now(timezone.utc)

    def add_team_member(self, user_id: str, email: str, role: str, permissions: List[str], added_by: str) -> bool:
        """Add a team member to the project"""
        # Check if user is already a member
        if any(member.user_id == user_id for member in self.team_members):
            return False
        
        member = ProjectMember(
            user_id=user_id,
            email=email,
            role=role,
            permissions=permissions,
            added_by=added_by
        )
        self.team_members.append(member)
        return True

    def remove_team_member(self, user_id: str) -> bool:
        """Remove a team member from the project"""
        initial_count = len(self.team_members)
        self.team_members = [member for member in self.team_members if member.user_id != user_id]
        return len(self.team_members) < initial_count

    def has_permission(self, user_id: str, permission: str) -> bool:
        """Check if user has specific permission in this project"""
        # Owner has all permissions
        if self.owner_id == user_id:
            return True
        
        # Check team member permissions
        for member in self.team_members:
            if member.user_id == user_id:
                return permission in member.permissions
        
        return False

    def get_member_role(self, user_id: str) -> Optional[str]:
        """Get user's role in this project"""
        if self.owner_id == user_id:
            return "owner"
        
        for member in self.team_members:
            if member.user_id == user_id:
                return member.role
        
        return None

    def effective_scan_mode(self) -> ScanMode:
        """Resolve the project mode, including documents created before modes."""
        if not isinstance(self.scan_config, ScanConfiguration):
            return ScanMode.REPOSITORY
        return infer_scan_mode(
            self.scan_config.scan_mode,
            repository_present=self.repository is not None,
            enabled_scanners=self.scan_config.enabled_scanners,
            dast_target_url=self.scan_config.dast_target_url,
            host_audit_enabled=self.scan_config.host_audit_enabled,
        )

    def to_dict_summary(self) -> Dict[str, Any]:
        """Convert to dictionary with summary information"""
        repo = self.repository
        source_getter = getattr(repo, "effective_credential_source", None)
        if callable(source_getter):
            source = source_getter()
            source_value = getattr(source, "value", source)
        else:
            source = getattr(repo, "credential_source", CredentialSource.NONE)
            source_value = getattr(source, "value", source)
        mode_getter = getattr(self, "effective_scan_mode", None)
        if callable(mode_getter):
            effective_mode = mode_getter()
            scan_mode_value = getattr(effective_mode, "value", effective_mode)
        else:
            scan_mode_value = "repository" if repo is not None else "live"
        scan_config = getattr(self, "scan_config", None)
        dast_target_url = (
            getattr(scan_config, "dast_target_url", None)
            if scan_mode_value != "repository" and scan_config is not None
            else None
        )
        return {
            "id": str(self.id),
            "name": self.name,
            "description": self.description,
            "category": self.category,
            "custom_category": getattr(self, "custom_category", None),
            "credential_source": source_value,
            "priority": self.priority,
            "status": self.status,
            "scan_mode": scan_mode_value,
            "repository_url": (
                strip_url_credentials(repo.url) if repo is not None else None
            ),
            "dast_target_url": dast_target_url,
            "total_scans": self.stats.total_scans,
            "last_scan": self.stats.last_scan_date,
            "security_score": self.stats.security_score,
            "vulnerability_count": {
                "critical": self.stats.critical_vulnerabilities,
                "high": self.stats.high_vulnerabilities,
                "medium": self.stats.medium_vulnerabilities,
                "low": self.stats.low_vulnerabilities
            },
            "created_at": self.created_at,
            "updated_at": self.updated_at
        }

    def to_response_dict(self) -> Dict[str, Any]:
        """Serialize without ever exposing stored credential material."""
        data = self.model_dump()
        repo = self.repository
        data["id"] = str(self.id)
        data["custom_category"] = getattr(self, "custom_category", None)
        if repo is None:
            data["repository"] = None
        else:
            source = repo.effective_credential_source()
            data["repository"] = {
                "url": repo.url,
                "branch": repo.branch,
                "credential_source": source,
                "has_saved_token": (
                    source == CredentialSource.TOKEN and bool(repo.access_token)
                ),
                "scan_paths": list(repo.scan_paths),
                "exclude_paths": list(repo.exclude_paths),
            }
        effective_mode = self.effective_scan_mode()
        scan_data = data.get("scan_config")
        if isinstance(scan_data, dict):
            scan_data["scan_mode"] = effective_mode
            scan_data["dast_authorized"] = bool(
                scan_data.get("dast_authorized")
                if effective_mode != ScanMode.REPOSITORY
                else False
            )
        return data


def _validated_scan_configuration(
    value: Optional[ScanConfiguration],
    *,
    check_prerequisites: bool = True,
    repository_present: Optional[bool] = None,
    mode: Optional[ScanMode] = None,
) -> Optional[ScanConfiguration]:
    """Reject unsupported project scanners and store the canonical selection."""
    if value is None:
        return None
    original_fields_set = set(value.model_fields_set)
    requested, selected, unsupported = resolve_repository_scan_types(
        value.enabled_scanners
    )
    if unsupported:
        raise ValueError(
            "Unsupported scanner categories: " + ", ".join(unsupported)
        )
    canonical_names = [
        name for name in requested if name in PROJECT_SCANNER_NAMES
    ]
    if canonical_names:
        resolved, _ = resolve_canonical_scanner_selection(requested)
        value.enabled_scanners = resolved or list(PROJECT_SCANNER_NAMES)
    else:
        value.enabled_scanners = selected or list(REPOSITORY_SCAN_TYPES)

    final_scanners, _ = resolve_canonical_scanner_selection(
        value.enabled_scanners
    )
    if value.dast_target_url:
        try:
            value.dast_target_url = normalize_dast_target_url(
                value.dast_target_url
            )
        except ValueError:
            if any(name in DAST_SCANNER_NAMES for name in final_scanners):
                raise
            if check_prerequisites:
                # In repository mode stale targets are cleared below; for DAST
                # modes an invalid target must still be rejected.
                requested_mode = mode if mode is not None else value.scan_mode
                try:
                    requested_scan_mode = (
                        normalize_scan_mode(requested_mode)
                        if requested_mode is not None
                        else infer_scan_mode(
                            None,
                            repository_present=(
                                True
                                if repository_present is None
                                else repository_present
                            ),
                            enabled_scanners=final_scanners,
                            host_audit_enabled=value.host_audit_enabled,
                        )
                    )
                except ValueError:
                    requested_scan_mode = ScanMode.REPOSITORY
                if requested_scan_mode != ScanMode.REPOSITORY:
                    raise
            value.dast_target_url = None

    if not check_prerequisites:
        # Partial updates are validated against the merged project config in
        # ProjectService so a partial scanner update can reuse a stored target.
        value.model_fields_set.clear()
        value.model_fields_set.update(original_fields_set)
        return value

    repo_present = True if repository_present is None else repository_present
    resolved_mode = mode if mode is not None else value.scan_mode
    if resolved_mode is None:
        resolved_mode = infer_scan_mode(
            None,
            repository_present=repo_present,
            enabled_scanners=(
                value.enabled_scanners
                if "enabled_scanners" in original_fields_set
                else []
            ),
            dast_target_url=value.dast_target_url,
            host_audit_enabled=value.host_audit_enabled,
        )
    else:
        resolved_mode = normalize_scan_mode(resolved_mode)

    if (
        "enabled_scanners" not in original_fields_set
        or not value.enabled_scanners
    ):
        value.enabled_scanners = default_scanners_for_mode(resolved_mode)
    final_scanners, _ = resolve_canonical_scanner_selection(
        value.enabled_scanners
    )
    if not final_scanners and resolved_mode != ScanMode.REPOSITORY:
        value.enabled_scanners = default_scanners_for_mode(resolved_mode)
        final_scanners, _ = resolve_canonical_scanner_selection(
            value.enabled_scanners
        )

    dast_selected = any(
        name in DAST_SCANNER_NAMES for name in final_scanners
    )
    host_selected = any(
        name in HOST_AUDIT_SCANNER_NAMES for name in final_scanners
    )
    only_dast_selected = bool(final_scanners) and all(
        name in DAST_SCANNER_NAMES for name in final_scanners
    )

    if resolved_mode == ScanMode.LIVE:
        if repo_present:
            raise ValueError("Live Application Scan does not use a repository.")
        if not final_scanners or not only_dast_selected:
            raise ValueError(
                "Live Application Scan supports only DAST scanners (Nuclei, ZAP)."
            )
        if not value.dast_target_url:
            raise ValueError("DAST scanners (Nuclei, ZAP) require a target URL.")
        value.dast_target_url = normalize_dast_target_url(
            value.dast_target_url
        )
        require_dast_authorization(value.dast_authorized)
        value.host_audit_enabled = False
    elif resolved_mode == ScanMode.REPOSITORY:
        if not repo_present:
            raise ValueError(
                "Repository URL is required for Repository Scans."
            )
        if dast_selected:
            raise ValueError(
                "DAST scanners require full_assessment or live scan mode."
            )
        if host_selected:
            raise ValueError(
                "Lynis host audit requires full_assessment scan mode."
            )
        value.dast_target_url = None
        value.dast_authorized = False
        value.dast_authorized_by = None
        value.dast_authorized_at = None
        value.host_audit_enabled = False
    else:
        if not repo_present:
            raise ValueError(
                "Repository URL is required for Full Security Assessments."
            )
        if not dast_selected:
            raise ValueError(
                "Full Security Assessment requires at least one DAST scanner "
                "(Nuclei or ZAP)."
            )
        if not value.dast_target_url:
            raise ValueError("DAST scanners (Nuclei, ZAP) require a target URL.")
        value.dast_target_url = normalize_dast_target_url(
            value.dast_target_url
        )
        require_dast_authorization(value.dast_authorized)
        value.host_audit_enabled = bool(
            host_selected and value.host_audit_enabled
        )
        if host_selected and not value.host_audit_enabled:
            raise ValueError(
                "Lynis requires explicit host audit opt-in for this project."
            )

    value.scan_mode = resolved_mode
    # Validation normalizes values but must not make defaults look like
    # explicitly submitted fields on partial project updates.
    value.model_fields_set.clear()
    value.model_fields_set.update(original_fields_set)
    return value


# Project Management DTOs
class ProjectCreateRequest(BaseModel):
    """Request model for creating a project"""
    name: str = Field(..., min_length=1, max_length=100, description="Project name")
    description: Optional[str] = Field(default=None, max_length=500, description="Project description")
    category: ProjectCategory = Field(default=ProjectCategory.OTHER, description="Project category")
    priority: ProjectPriority = Field(default=ProjectPriority.MEDIUM, description="Project priority")
    repository: Optional[RepositoryConfig] = Field(
        default=None,
        description="Repository configuration (omit for Live Application Scan)",
    )
    scan_config: Optional[ScanConfiguration] = Field(default=None, description="Scan configuration")
    tags: List[str] = Field(default_factory=list, description="Project tags")
    custom_category: Optional[str] = Field(default=None, description="Custom category when category is other")
    access_token: Optional[str] = Field(default=None, max_length=1024)
    use_github_connection: bool = False

    @field_validator("repository")
    @classmethod
    def _reject_embedded_credentials(
        cls, value: Optional[RepositoryConfig]
    ) -> Optional[RepositoryConfig]:
        if value is not None and has_embedded_credentials(value.url):
            raise ValueError(
                "Repository URL must not embed credentials; use access_token instead"
            )
        return value

    @field_validator("custom_category")
    @classmethod
    def _clean_custom_category(cls, value: Optional[str]) -> Optional[str]:
        return clean_custom_category(value)

    @field_validator("scan_config")
    @classmethod
    def _validate_scan_config(
        cls, value: Optional[ScanConfiguration]
    ) -> Optional[ScanConfiguration]:
        return _validated_scan_configuration(value, check_prerequisites=False)

    @model_validator(mode="after")
    def _validate_request(self) -> "ProjectCreateRequest":
        repo = self.repository
        body_token = (repo.access_token or None) if repo is not None else None
        if repo is None:
            if self.access_token or self.use_github_connection:
                raise ValueError(
                    "Live Application Scan does not use repository credentials"
                )
        else:
            if self.access_token and body_token:
                raise ValueError("Choose either a project access token or a GitHub connection")
            if self.use_github_connection and (self.access_token or body_token):
                raise ValueError("Choose either a project access token or a GitHub connection")

        cfg = self.scan_config or ScanConfiguration()
        self.scan_config = _validated_scan_configuration(
            cfg,
            repository_present=repo is not None,
            mode=cfg.scan_mode,
        )
        return self

    class Config:
        json_schema_extra = {
            "example": {
                "name": "E-commerce API",
                "description": "Main e-commerce platform API service",
                "category": "api_service",
                "priority": "high",
                "repository": {
                    "url": "https://github.com/company/ecommerce-api",
                    "branch": "main",
                    "scan_paths": ["/src", "/api"]
                },
                "tags": ["api", "production", "critical"]
            }
        }


class ProjectUpdateRequest(BaseModel):
    """Request model for updating a project"""
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=500)
    category: Optional[ProjectCategory] = Field(default=None)
    priority: Optional[ProjectPriority] = Field(default=None)
    status: Optional[ProjectStatus] = Field(default=None)
    repository: Optional[RepositoryConfig] = Field(default=None)
    scan_config: Optional[ScanConfiguration] = Field(default=None)
    tags: Optional[List[str]] = Field(default=None)
    custom_category: Optional[str] = Field(default=None, description="Custom category when category is other")
    access_token: Optional[str] = Field(default=None, max_length=1024)
    use_github_connection: bool = False
    clear_credential: bool = False

    @field_validator("repository")
    @classmethod
    def _reject_embedded_credentials(
        cls, value: Optional[RepositoryConfig]
    ) -> Optional[RepositoryConfig]:
        if value is not None and has_embedded_credentials(value.url):
            raise ValueError(
                "Repository URL must not embed credentials; use access_token instead"
            )
        return value

    @field_validator("custom_category")
    @classmethod
    def _clean_custom_category(cls, value: Optional[str]) -> Optional[str]:
        return clean_custom_category(value)

    @field_validator("scan_config")
    @classmethod
    def _validate_scan_config(
        cls, value: Optional[ScanConfiguration]
    ) -> Optional[ScanConfiguration]:
        # Partial updates are validated against the merged project config in
        # ProjectService.update_project; here we only reject bad selectors or
        # malformed URLs before merging.
        return _validated_scan_configuration(value, check_prerequisites=False)

    @model_validator(mode="after")
    def _validate_credential_choice(self) -> "ProjectUpdateRequest":
        body_token = (
            self.repository.access_token
            if self.repository is not None and "access_token" in self.repository.model_fields_set
            else None
        )
        if self.access_token and body_token:
            raise ValueError("Choose either a project access token or a GitHub connection")
        token = self.access_token or body_token
        if self.use_github_connection and token:
            raise ValueError("Choose either a project access token or a GitHub connection")
        if self.clear_credential and (self.use_github_connection or token):
            raise ValueError("Choose one credential change per request")
        return self


class TeamMemberRequest(BaseModel):
    """Request model for adding/updating team members"""
    email: str = Field(..., description="User email")
    role: str = Field(..., description="Project role")
    permissions: List[str] = Field(..., description="Specific permissions")
    
    class Config:
        json_schema_extra = {
            "example": {
                "email": "developer@company.com",
                "role": "developer",
                "permissions": ["scan", "view_reports", "manage_settings"]
            }
        }


class RepositoryConfigResponse(BaseModel):
    """Repository configuration for API responses (excludes sensitive fields)"""
    url: str
    branch: str
    credential_source: CredentialSource = CredentialSource.NONE
    has_saved_token: bool = False
    scan_paths: List[str]
    exclude_paths: List[str]

    @field_validator("url")
    @classmethod
    def _redact_url_credentials(cls, value: str) -> str:
        return strip_url_credentials(value)

    class Config:
        json_schema_extra = {
            "example": {
                "url": "https://github.com/user/repo",
                "branch": "main",
                "scan_paths": ["/src", "/api"],
                "exclude_paths": ["/tests", "/docs"]
            }
        }


class ProjectResponse(BaseModel):
    """Response model for project data"""
    id: str
    name: str
    description: Optional[str]
    category: ProjectCategory
    custom_category: Optional[str] = None
    priority: ProjectPriority
    status: ProjectStatus
    repository: Optional[RepositoryConfigResponse]
    scan_config: ScanConfiguration
    owner_id: str
    team_members: List[ProjectMember]
    tags: List[str]
    stats: ProjectStats
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True
