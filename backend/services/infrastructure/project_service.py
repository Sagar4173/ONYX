"""
Project Management Service for ONYX Platform
Handles project CRUD operations, team management, and business logic
"""
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from beanie.operators import And, In, Or, RegEx
from bson import ObjectId
from fastapi import HTTPException, status

from config import settings
from models.project import (
    CredentialSource,
    Project,
    ProjectCategory,
    ProjectCreateRequest,
    ProjectPriority,
    ProjectStatus,
    ProjectUpdateRequest,
    ScanConfiguration,
    TeamMemberRequest,
    _validated_scan_configuration,
    clean_custom_category,
)
from models.report import ScanReport, WebhookEvent
from models.user import User
from services.infrastructure.repository_credentials import is_canonical_github_url
from services.integrations.github_oauth_service import get_github_oauth_service
from utils.log_sanitization import sanitize_log_value
from utils.scan_scoring import (
    calculate_stage_coverage,
    coverage_fields,
    report_security_score,
)
from utils.scan_selection import ScanMode, infer_scan_mode, normalize_scan_mode
from utils.secret_storage import SecretStorageError, encrypt_secret, is_encrypted_secret

logger = logging.getLogger(__name__)


def _encrypt_token_or_400(token: str) -> str:
    try:
        encrypted = encrypt_secret(token)
    except SecretStorageError:
        encrypted = None
    if not encrypted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Project token could not be stored securely. Try again.",
        )
    return encrypted


async def _ensure_connection_binding_allowed(url: str, owner_id: str) -> None:
    if not settings.github_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub connection is not configured on this server.",
        )
    if not is_canonical_github_url(url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "GitHub connection can only be used with "
                "https://github.com/owner/repo repositories."
            ),
        )
    oauth = get_github_oauth_service()
    if not await oauth.has_active_connection(owner_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The project owner does not have an active GitHub connection.",
        )


class ProjectService:
    """Service for managing projects"""
    
    def __init__(self):
        self.default_permissions = {
            "owner": ["all"],
            "admin": ["scan", "view_reports", "manage_settings", "manage_team", "delete"],
            "developer": ["scan", "view_reports", "manage_settings"],
            "viewer": ["view_reports"],
            "scanner": ["scan", "view_reports"]
        }
    
    async def create_project(self, project_data: ProjectCreateRequest, owner_id: str) -> Project:
        """Create a new project with encrypted credentials and validated category."""
        existing = await Project.find_one(
            And(Project.name == project_data.name, Project.owner_id == owner_id)
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Project '{project_data.name}' already exists",
            )

        repository = None
        if project_data.repository is not None:
            repository = project_data.repository.model_copy(deep=True)
            repository.scan_paths = list(repository.scan_paths)
            repository.exclude_paths = list(repository.exclude_paths)
            repository.access_token = None
            repository.credential_source = CredentialSource.NONE

            token = (
                project_data.access_token
                or project_data.repository.access_token
                or None
            )
            if project_data.use_github_connection:
                await _ensure_connection_binding_allowed(repository.url, owner_id)
                repository.credential_source = CredentialSource.GITHUB_CONNECTION
            elif token:
                repository.access_token = _encrypt_token_or_400(token)
                repository.credential_source = CredentialSource.TOKEN

        if project_data.scan_config is not None:
            scan_config = project_data.scan_config.model_copy(deep=True)
        else:
            scan_config = _validated_scan_configuration(
                ScanConfiguration(),
                repository_present=repository is not None,
            )
        now = datetime.now(timezone.utc)
        if scan_config.dast_authorized:
            scan_config.dast_authorized_by = owner_id
            scan_config.dast_authorized_at = now
        else:
            scan_config.dast_authorized_by = None
            scan_config.dast_authorized_at = None

        custom_category = (
            clean_custom_category(project_data.custom_category)
            if project_data.category == ProjectCategory.OTHER
            else None
        )

        project = Project(
            name=project_data.name,
            description=project_data.description,
            category=project_data.category,
            custom_category=custom_category,
            priority=project_data.priority,
            repository=repository,
            scan_config=scan_config,
            owner_id=owner_id,
            tags=project_data.tags,
            created_by=owner_id,
        )

        await project.save()
        return project
    
    async def get_project_by_id(self, project_id: str, user_id: str) -> Optional[Project]:
        """Get project by ID with permission check"""
        try:
            project = await Project.get(project_id)
            if not project:
                return None
            
            # Check if user has access to this project
            if not await self.user_has_access(project, user_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You don't have access to this project"
                )
            
            return project
        except Exception as e:
            if isinstance(e, HTTPException):
                raise
            return None
    
    async def get_user_projects(
        self, 
        user_id: str, 
        status_filter: Optional[ProjectStatus] = None,
        category_filter: Optional[ProjectCategory] = None,
        priority_filter: Optional[ProjectPriority] = None,
        search_query: Optional[str] = None,
        skip: int = 0,
        limit: int = 50
    ) -> Tuple[List[Project], int]:
        """Get projects accessible to user with filters"""
        
        # Base query - projects owned by user or where user is team member
        base_conditions = [
            Or(
                Project.owner_id == user_id,
                Project.team_members.user_id == user_id
            ),
            # Always exclude deleted projects unless explicitly filtering for them
            Project.status != ProjectStatus.DELETED
        ]
        
        # Add filters (if user explicitly wants deleted projects, they can filter)
        if status_filter:
            # If filtering for deleted, remove the exclusion and add the filter
            if status_filter == ProjectStatus.DELETED:
                base_conditions = [
                    Or(
                        Project.owner_id == user_id,
                        Project.team_members.user_id == user_id
                    ),
                    Project.status == status_filter
                ]
            else:
                base_conditions.append(Project.status == status_filter)
        
        if category_filter:
            base_conditions.append(Project.category == category_filter)
        
        if priority_filter:
            base_conditions.append(Project.priority == priority_filter)
        
        # Search functionality
        if search_query:
            search_conditions = [
                RegEx(Project.name, search_query, "i"),
                RegEx(Project.description, search_query, "i"),
                In(Project.tags, [search_query])
            ]
            base_conditions.append(Or(*search_conditions))
        
        # Combine all conditions
        query = And(*base_conditions) if len(base_conditions) > 1 else base_conditions[0]
        
        # Get total count
        total = await Project.find(query).count()
        
        # Get projects with pagination
        projects = await Project.find(query).sort(-Project.created_at).skip(skip).limit(limit).to_list()
        
        return projects, total
    
    async def update_project(
        self,
        project_id: str,
        update_data: ProjectUpdateRequest,
        user_id: str,
    ) -> Project:
        """Update project with permission, credential, and hidden-field rules."""
        project = await self.get_project_by_id(project_id, user_id)
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found",
            )
        if not await self.user_has_permission(project, user_id, "manage_settings"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to edit this project",
            )

        fields_set = update_data.model_fields_set
        now = datetime.now(timezone.utc)
        current_repo = project.repository
        current_scan = project.scan_config
        current_mode = project.effective_scan_mode()

        incoming_scan = (
            update_data.scan_config
            if "scan_config" in fields_set and update_data.scan_config is not None
            else None
        )
        incoming_repo_provided = "repository" in fields_set
        incoming_repo = (
            update_data.repository if incoming_repo_provided else None
        )

        merged_scan = current_scan.model_copy(deep=True)
        if incoming_scan is not None:
            for field in incoming_scan.model_fields_set:
                setattr(merged_scan, field, getattr(incoming_scan, field))

        if incoming_repo_provided and incoming_repo is None:
            updated_repo = None
        elif incoming_repo is not None:
            if current_repo is None:
                updated_repo = incoming_repo.model_copy(deep=True)
                updated_repo.scan_paths = list(updated_repo.scan_paths)
                updated_repo.exclude_paths = list(updated_repo.exclude_paths)
                updated_repo.access_token = None
                updated_repo.credential_source = CredentialSource.NONE
            else:
                updated_repo = current_repo.model_copy(deep=True)
                updated_repo.scan_paths = list(current_repo.scan_paths)
                updated_repo.exclude_paths = list(current_repo.exclude_paths)
                if "url" in incoming_repo.model_fields_set:
                    updated_repo.url = incoming_repo.url
                if "branch" in incoming_repo.model_fields_set:
                    updated_repo.branch = incoming_repo.branch
                if "scan_paths" in incoming_repo.model_fields_set:
                    updated_repo.scan_paths = list(incoming_repo.scan_paths)
                if "exclude_paths" in incoming_repo.model_fields_set:
                    updated_repo.exclude_paths = list(incoming_repo.exclude_paths)
        else:
            updated_repo = (
                current_repo.model_copy(deep=True)
                if current_repo is not None
                else None
            )

        if incoming_repo is not None and current_repo is None:
            updated_repo.scan_paths = list(updated_repo.scan_paths)
            updated_repo.exclude_paths = list(updated_repo.exclude_paths)
        elif updated_repo is not None and current_repo is not None:
            updated_repo.scan_paths = list(updated_repo.scan_paths)
            updated_repo.exclude_paths = list(updated_repo.exclude_paths)

        explicit_mode_field = (
            incoming_scan is not None
            and "scan_mode" in incoming_scan.model_fields_set
        )
        requested_mode = (
            incoming_scan.scan_mode if explicit_mode_field else current_mode
        )
        if requested_mode is None:
            mode = infer_scan_mode(
                None,
                repository_present=updated_repo is not None,
                enabled_scanners=merged_scan.enabled_scanners,
                dast_target_url=merged_scan.dast_target_url,
                host_audit_enabled=merged_scan.host_audit_enabled,
            )
        else:
            try:
                mode = normalize_scan_mode(requested_mode)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=str(exc),
                ) from exc

        if mode == ScanMode.LIVE:
            if incoming_repo_provided and incoming_repo is not None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Live Application Scan does not use a repository.",
                )
            if (
                update_data.access_token
                or update_data.use_github_connection
                or (incoming_repo is not None and incoming_repo.access_token)
            ):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        "Live Application Scan does not use repository "
                        "credentials."
                    ),
                )
            updated_repo = None
        elif updated_repo is None:
            label = (
                "Full Security Assessments"
                if mode == ScanMode.FULL_ASSESSMENT
                else "Repository Scans"
            )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Repository URL is required for {label}.",
            )

        mode_changed = mode != current_mode
        if mode_changed and (
            incoming_scan is None
            or "enabled_scanners" not in incoming_scan.model_fields_set
        ):
            merged_scan.enabled_scanners = []

        old_target = (current_scan.dast_target_url or "").strip()
        new_target = (merged_scan.dast_target_url or "").strip()
        target_changed = old_target != new_target
        auth_explicit = (
            incoming_scan is not None
            and "dast_authorized" in incoming_scan.model_fields_set
        )
        if target_changed and not (
            auth_explicit and bool(incoming_scan.dast_authorized)
        ):
            merged_scan.dast_authorized = False
            merged_scan.dast_authorized_by = None
            merged_scan.dast_authorized_at = None
        if merged_scan.dast_authorized:
            if (
                target_changed
                or auth_explicit
                or mode_changed
                or not merged_scan.dast_authorized_by
            ):
                merged_scan.dast_authorized_by = user_id
                merged_scan.dast_authorized_at = now
        else:
            merged_scan.dast_authorized_by = None
            merged_scan.dast_authorized_at = None

        try:
            merged_scan = _validated_scan_configuration(
                merged_scan,
                repository_present=updated_repo is not None,
                mode=mode,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

        explicit_token = update_data.access_token or None
        if (
            explicit_token is None
            and incoming_repo is not None
            and "access_token" in incoming_repo.model_fields_set
        ):
            explicit_token = incoming_repo.access_token or None

        if updated_repo is not None:
            old_url = (
                (current_repo.url or "").strip()
                if current_repo is not None
                else ""
            )
            new_url = (updated_repo.url or "").strip()
            url_changed = old_url != new_url
            current_source = (
                current_repo.effective_credential_source()
                if current_repo is not None
                else CredentialSource.NONE
            )

            if (
                update_data.clear_credential
                and current_source == CredentialSource.GITHUB_CONNECTION
                and project.owner_id != user_id
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        "Only the project owner can remove a GitHub "
                        "connection from this project."
                    ),
                )
            if update_data.use_github_connection:
                if project.owner_id != user_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=(
                            "Only the project owner can bind a GitHub "
                            "connection."
                        ),
                    )
                await _ensure_connection_binding_allowed(
                    new_url, project.owner_id
                )

            if url_changed or update_data.clear_credential:
                updated_repo.access_token = None
                updated_repo.credential_source = CredentialSource.NONE
            if update_data.use_github_connection:
                updated_repo.access_token = None
                updated_repo.credential_source = CredentialSource.GITHUB_CONNECTION
            elif explicit_token:
                updated_repo.access_token = _encrypt_token_or_400(explicit_token)
                updated_repo.credential_source = CredentialSource.TOKEN
            elif not (url_changed or update_data.clear_credential):
                stored = updated_repo.access_token
                if stored:
                    if not is_encrypted_secret(stored):
                        stored = _encrypt_token_or_400(stored)
                    updated_repo.access_token = stored
                    updated_repo.credential_source = CredentialSource.TOKEN

        excluded = {
            "repository",
            "scan_config",
            "category",
            "custom_category",
            "access_token",
            "use_github_connection",
            "clear_credential",
        }
        for field in fields_set - excluded:
            setattr(project, field, getattr(update_data, field))

        previous_category = project.category
        if "category" in fields_set and update_data.category is not None:
            project.category = update_data.category
        if project.category != ProjectCategory.OTHER:
            project.custom_category = None
        elif "custom_category" in fields_set:
            project.custom_category = clean_custom_category(update_data.custom_category)
        elif previous_category != ProjectCategory.OTHER:
            project.custom_category = None

        project.repository = updated_repo
        project.scan_config = merged_scan

        project.updated_at = datetime.now(timezone.utc)
        project.updated_by = user_id
        await project.save()
        return project
    
    async def delete_project(self, project_id: str, user_id: str, hard_delete: bool = True) -> bool:
        """Delete project permanently or soft delete, including all related data"""
        project = await self.get_project_by_id(project_id, user_id)
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found"
            )
        
        # Only owner can delete project
        if project.owner_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only project owner can delete the project"
            )
        
        if hard_delete:
            # Delete only data linked to this project id. Names and repository
            # URLs are shared across projects and must never drive deletion.
            deleted_reports_count = 0
            deleted_events_count = 0

            try:
                project_id_str = str(project.id)
                related_reports = await ScanReport.find(
                    ScanReport.project_id == project_id_str
                ).to_list()
                related_scan_ids = [
                    str(report.scan_id)
                    for report in related_reports
                    if report.scan_id
                ]

                result = await ScanReport.find(
                    ScanReport.project_id == project_id_str
                ).delete()
                if result:
                    deleted_reports_count = (
                        result.deleted_count
                        if hasattr(result, "deleted_count")
                        else 0
                    )

                if related_scan_ids:
                    events_result = await WebhookEvent.find(
                        In(WebhookEvent.scan_report_id, related_scan_ids)
                    ).delete()
                    if events_result:
                        deleted_events_count = (
                            events_result.deleted_count
                            if hasattr(events_result, "deleted_count")
                            else 0
                        )

                logger.info(
                    f"Deleted {sanitize_log_value(deleted_reports_count)} scan reports and "
                    f"{sanitize_log_value(deleted_events_count)} webhook events for project "
                    f"{sanitize_log_value(project_id)}"
                )
            except Exception as e:
                logger.warning(f"Error deleting related data for project {sanitize_log_value(project_id)}: {sanitize_log_value(e)}")
            
            # Permanently delete the project from database
            await project.delete()
            logger.info(f"Project {sanitize_log_value(project_id)} and all related data permanently deleted by user {sanitize_log_value(user_id)}")
        else:
            # Soft delete - just change status
            project.status = ProjectStatus.DELETED
            project.updated_at = datetime.now(timezone.utc)
            project.updated_by = user_id
            await project.save()
            logger.info(f"Project {sanitize_log_value(project_id)} soft deleted by user {sanitize_log_value(user_id)}")
        
        return True
    
    async def add_team_member(
        self, 
        project_id: str, 
        member_data: TeamMemberRequest, 
        user_id: str
    ) -> Project:
        """Add team member to project"""
        project = await self.get_project_by_id(project_id, user_id)
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found"
            )
        
        # Check if user has permission to manage team
        if not await self.user_has_permission(project, user_id, "manage_team"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to manage team members"
            )
        
        # Find user by email
        user = await User.find_one(User.email == member_data.email)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User with email {member_data.email} not found"
            )
        
        # Add team member
        success = project.add_team_member(
            user_id=str(user.id),
            email=member_data.email,
            role=member_data.role,
            permissions=member_data.permissions,
            added_by=user_id
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User is already a team member"
            )
        
        project.updated_at = datetime.now(timezone.utc)
        project.updated_by = user_id
        
        await project.save()
        return project
    
    async def remove_team_member(self, project_id: str, member_user_id: str, user_id: str) -> Project:
        """Remove team member from project"""
        project = await self.get_project_by_id(project_id, user_id)
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found"
            )
        
        # Check if user has permission to manage team
        if not await self.user_has_permission(project, user_id, "manage_team"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to manage team members"
            )
        
        # Cannot remove owner
        if project.owner_id == member_user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remove project owner"
            )
        
        success = project.remove_team_member(member_user_id)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Team member not found"
            )
        
        project.updated_at = datetime.now(timezone.utc)
        project.updated_by = user_id
        
        await project.save()
        return project
    
    async def get_project_stats(self, project_id: str, user_id: str) -> Dict[str, Any]:
        """Get detailed project statistics
        """
        project = await self.get_project_by_id(project_id, user_id)
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found"
            )

        report_filter = {
            "$or": [
                {"project_id": str(project.id)},
                {"project_id": None, "project_name": project.name},
            ]
        }
        # Get recent scan reports for this project
        recent_reports = await ScanReport.find(report_filter).sort(
            [("started_at", -1), ("created_at", -1)]
        ).limit(10).to_list()

        # Calculate trends
        vulnerability_trend = []
        score_trend = []

        for report in reversed(recent_reports):
            severity_dist = report.findings_by_severity or {}
            total_vulns = sum(severity_dist.values())
            vulnerability_trend.append({
                "date": report.started_at or report.created_at,
                "count": total_vulns
            })
            score = report_security_score(report)
            if score is None:
                score = project.stats.security_score if project.stats.total_scans > 0 else 0
            score_trend.append({
                "date": report.started_at or report.created_at,
                "score": score
            })

        basic_stats = project.stats.model_dump()
        if recent_reports:
            latest = recent_reports[0]
            latest_severity = latest.findings_by_severity or {}
            if latest_severity:
                basic_stats["critical_vulnerabilities"] = int(latest_severity.get("critical", 0) or 0)
                basic_stats["high_vulnerabilities"] = int(latest_severity.get("high", 0) or 0)
                basic_stats["medium_vulnerabilities"] = int(latest_severity.get("medium", 0) or 0)
                basic_stats["low_vulnerabilities"] = int(latest_severity.get("low", 0) or 0)
            latest_score = report_security_score(latest)
            if latest_score is not None:
                basic_stats["security_score"] = latest_score
            latest_status = getattr(latest, "status", None)
            basic_stats["last_scan_status"] = (
                latest_status.value if hasattr(latest_status, "value") else latest_status
            )
            basic_stats["last_scan_id"] = getattr(latest, "scan_id", None)
            basic_stats["last_scan_date"] = (
                getattr(latest, "completed_at", None)
                or getattr(latest, "started_at", None)
                or getattr(latest, "created_at", None)
            )

            latest_metadata = getattr(latest, "metadata", None)
            if not isinstance(latest_metadata, dict):
                latest_metadata = {}
            latest_coverage = None
            if isinstance(latest_metadata.get("stage_coverage"), dict):
                latest_coverage = latest_metadata["stage_coverage"]
            elif any(
                key in latest_metadata
                for key in ("scan_types", "tools_used", "failed_tools")
            ):
                latest_coverage = calculate_stage_coverage(
                    latest_metadata.get("scan_types"),
                    latest_metadata.get("tools_used")
                    if "tools_used" in latest_metadata
                    else None,
                    latest_metadata.get("failed_tools"),
                )
            if latest_coverage is not None:
                basic_stats.update(coverage_fields(latest_coverage))

        return {
            "basic_stats": basic_stats,
            "recent_scans": len(recent_reports),
            "vulnerability_trend": vulnerability_trend,
            "security_score_trend": score_trend,
            "team_size": len(project.team_members) + 1,  # +1 for owner
            "last_activity": project.updated_at
        }
    
    async def user_has_access(self, project: Project, user_id: str) -> bool:
        """Check if user has access to project"""
        # Owner always has access
        if project.owner_id == user_id:
            return True
        
        # Check if user is team member
        return any(member.user_id == user_id for member in project.team_members)
    
    async def user_has_permission(self, project: Project, user_id: str, permission: str) -> bool:
        """Check if user has specific permission"""
        # Owner has all permissions
        if project.owner_id == user_id:
            return True
        
        # Check team member permissions
        for member in project.team_members:
            if member.user_id == user_id:
                return permission in member.permissions or "all" in member.permissions
        
        return False
    
    async def get_project_analytics(self, user_id: str) -> Dict[str, Any]:
        """Get user's project analytics overview"""
        # Get all accessible, non-deleted projects (no pagination cap).
        query = And(
            Or(Project.owner_id == user_id, Project.team_members.user_id == user_id),
            Project.status != ProjectStatus.DELETED,
        )
        projects = await Project.find(query).to_list()
        total = len(projects)
        
        # Calculate analytics
        stats = {
            "total_projects": total,
            "active_projects": 0,
            "total_scans": 0,
            "total_vulnerabilities": 0,
            "average_security_score": 0,
            "category_distribution": {},
            "priority_distribution": {},
            "recent_activity": []
        }
        
        total_scores = 0
        project_with_scores = 0
        
        for project in projects:
            if project.status == ProjectStatus.ACTIVE:
                stats["active_projects"] += 1
            
            stats["total_scans"] += project.stats.total_scans
            
            # Vulnerability counts
            stats["total_vulnerabilities"] += (
                project.stats.critical_vulnerabilities +
                project.stats.high_vulnerabilities +
                project.stats.medium_vulnerabilities +
                project.stats.low_vulnerabilities
            )
            
            # Security scores (only scored projects count toward the average)
            if project.stats.total_scans > 0:
                total_scores += project.stats.security_score
                project_with_scores += 1
            
            # Category distribution
            category = project.category.value
            stats["category_distribution"][category] = stats["category_distribution"].get(category, 0) + 1
            
            # Priority distribution
            priority = project.priority.value
            stats["priority_distribution"][priority] = stats["priority_distribution"].get(priority, 0) + 1
            
            # Recent activity
            stats["recent_activity"].append({
                "project_name": project.name,
                "last_scan": project.stats.last_scan_date,
                "updated_at": project.updated_at
            })
        
        # Calculate average security score
        if project_with_scores > 0:
            stats["average_security_score"] = total_scores / project_with_scores
        
        # Sort recent activity
        stats["recent_activity"].sort(key=lambda x: x["updated_at"] or datetime.min, reverse=True)
        stats["recent_activity"] = stats["recent_activity"][:10]  # Limit to 10 items
        
        return stats
    
    async def update_project_from_scan(self, project_name: str, scan_results: Dict[str, Any], repository_url: str = None) -> Optional[Project]:
        """Update project statistics from scan results
        
        Tries to find the project by:
        1. Project ID (if project_name is a valid ObjectId)
        2. Project name
        3. Repository URL
        """
        
        project = None
        
        # First, try to find by project ID if it looks like an ObjectId
        if project_name and len(project_name) == 24:
            try:
                project = await Project.get(ObjectId(project_name))
            except Exception:
                # Best-effort operation; a recoverable failure must not mask the primary result.
                _ = None
        
        # If not found, try by project name
        if not project and project_name:
            project = await Project.find_one(Project.name == project_name)
        
        # If still not found, try by repository URL
        if not project and repository_url:
            project = await Project.find_one(Project.repository.url == repository_url)
        
        if not project:
            return None
        
        # Update stats
        project.update_stats(scan_results)
        project.updated_at = datetime.now(timezone.utc)
        
        await project.save()
        return project
