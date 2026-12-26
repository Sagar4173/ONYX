"""
Scan Comparison Service
Compare security scans to track fixed vulnerabilities, new issues, and regressions
Provides delta analysis between scans for tracking remediation progress
"""
import hashlib
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple

from models.base import SeverityLevel
from models.report import ScanReport, ScanStatus

__all__ = [
    "Finding",
    "FindingChange",
    "ChangeType",
    "ScanSummary",
    "ComparisonResult",
    "ScanComparisonService",
    "get_scan_comparison_service",
]

# Use SeverityLevel from models.base for consistency
FindingSeverity = SeverityLevel


@dataclass
class Finding:
    """Represents a single security finding"""
    id: str
    rule_id: str
    title: str
    description: str
    severity: FindingSeverity
    file_path: str
    line_start: int
    line_end: Optional[int] = None
    code_snippet: Optional[str] = None
    scanner: str = ""
    category: str = ""
    cwe_ids: List[str] = field(default_factory=list)
    owasp_ids: List[str] = field(default_factory=list)
    remediation: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        """Generate unique fingerprint for this finding"""
        # Use rule, file, and approximate location for matching
        data = f"{self.rule_id}:{self.file_path}:{self.line_start}"
        return hashlib.sha256(data.encode()).hexdigest()[:16]


@dataclass
class FindingChange:
    """Represents a change in a finding between scans"""
    change_type: 'ChangeType'
    finding: Finding
    previous_finding: Optional[Finding] = None
    severity_change: Optional[Tuple[str, str]] = None  # (old, new)
    notes: Optional[str] = None


class ChangeType(Enum):
    """Type of change between scans"""
    FIXED = "fixed"
    NEW = "new"
    UNCHANGED = "unchanged"
    REINTRODUCED = "reintroduced"  # Was fixed, now back
    MODIFIED = "modified"  # Same issue, different severity


@dataclass
class ScanSummary:
    """Summary of a single scan"""
    scan_id: str
    timestamp: datetime
    project_id: str
    branch: Optional[str] = None
    commit_sha: Optional[str] = None
    total_findings: int = 0
    critical: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    info: int = 0
    scanners_used: List[str] = field(default_factory=list)
    duration_seconds: Optional[float] = None


@dataclass
class ComparisonResult:
    """Result of comparing two scans"""
    base_scan: ScanSummary
    compare_scan: ScanSummary
    
    # Counts
    fixed_count: int = 0
    new_count: int = 0
    unchanged_count: int = 0
    reintroduced_count: int = 0
    modified_count: int = 0
    
    # Changes by severity
    fixed_by_severity: Dict[str, int] = field(default_factory=dict)
    new_by_severity: Dict[str, int] = field(default_factory=dict)
    
    # Detailed changes
    fixed: List[FindingChange] = field(default_factory=list)
    new: List[FindingChange] = field(default_factory=list)
    unchanged: List[FindingChange] = field(default_factory=list)
    reintroduced: List[FindingChange] = field(default_factory=list)
    modified: List[FindingChange] = field(default_factory=list)
    
    # Metrics
    improvement_score: float = 0.0  # Positive = improved, negative = degraded
    net_change: int = 0  # new - fixed
    
    # Insights
    summary: str = ""
    highlights: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)


class ScanComparisonService:
    """
    Service for comparing security scans and tracking remediation progress.
    Provides delta analysis to show what's fixed, new, and unchanged.
    """

    def __init__(self, db=None):
        self.db = db
        self._cache: Dict[str, Any] = {}

    async def compare_scans(
        self,
        base_scan_id: str,
        compare_scan_id: str,
        include_unchanged: bool = False
    ) -> ComparisonResult:
        """
        Compare two scans and return detailed delta.
        
        Args:
            base_scan_id: The older/baseline scan ID
            compare_scan_id: The newer/current scan ID
            include_unchanged: Whether to include unchanged findings
            
        Returns:
            ComparisonResult with all changes
        """
        # Load scans
        base_scan = await self._load_scan(base_scan_id)
        compare_scan = await self._load_scan(compare_scan_id)
        
        if not base_scan or not compare_scan:
            raise ValueError("One or both scans not found")

        # Load findings
        base_findings = await self._load_findings(base_scan_id)
        compare_findings = await self._load_findings(compare_scan_id)
        
        # Create fingerprint maps
        base_map = {f.fingerprint: f for f in base_findings}
        compare_map = {f.fingerprint: f for f in compare_findings}
        
        # Track historical fixed findings for reintroduction detection
        historical_fixed = await self._get_historical_fixed(
            base_scan.project_id,
            before_date=base_scan.timestamp
        )
        
        # Classify changes
        fixed: List[FindingChange] = []
        new: List[FindingChange] = []
        unchanged: List[FindingChange] = []
        reintroduced: List[FindingChange] = []
        modified: List[FindingChange] = []
        
        # Find fixed (in base but not in compare)
        for fp, finding in base_map.items():
            if fp not in compare_map:
                fixed.append(FindingChange(
                    change_type=ChangeType.FIXED,
                    finding=finding,
                    notes="Finding has been remediated"
                ))
            else:
                compare_finding = compare_map[fp]
                if finding.severity != compare_finding.severity:
                    modified.append(FindingChange(
                        change_type=ChangeType.MODIFIED,
                        finding=compare_finding,
                        previous_finding=finding,
                        severity_change=(finding.severity.value, compare_finding.severity.value)
                    ))
                elif include_unchanged:
                    unchanged.append(FindingChange(
                        change_type=ChangeType.UNCHANGED,
                        finding=compare_finding
                    ))

        # Find new (in compare but not in base)
        for fp, finding in compare_map.items():
            if fp not in base_map:
                # Check if it's a reintroduction
                if fp in historical_fixed:
                    reintroduced.append(FindingChange(
                        change_type=ChangeType.REINTRODUCED,
                        finding=finding,
                        notes="This vulnerability was previously fixed and has been reintroduced"
                    ))
                else:
                    new.append(FindingChange(
                        change_type=ChangeType.NEW,
                        finding=finding
                    ))

        # Calculate severity breakdowns
        fixed_by_severity = self._count_by_severity(fixed)
        new_by_severity = self._count_by_severity(new)

        # Calculate metrics
        improvement_score = self._calculate_improvement_score(fixed, new, reintroduced)
        net_change = len(new) + len(reintroduced) - len(fixed)

        # Generate insights
        summary = self._generate_summary(fixed, new, reintroduced, modified)
        highlights = self._generate_highlights(fixed, new, reintroduced, modified)
        recommendations = self._generate_recommendations(new, reintroduced)

        return ComparisonResult(
            base_scan=base_scan,
            compare_scan=compare_scan,
            fixed_count=len(fixed),
            new_count=len(new),
            unchanged_count=len(unchanged),
            reintroduced_count=len(reintroduced),
            modified_count=len(modified),
            fixed_by_severity=fixed_by_severity,
            new_by_severity=new_by_severity,
            fixed=fixed,
            new=new,
            unchanged=unchanged if include_unchanged else [],
            reintroduced=reintroduced,
            modified=modified,
            improvement_score=improvement_score,
            net_change=net_change,
            summary=summary,
            highlights=highlights,
            recommendations=recommendations
        )

    async def compare_with_latest(
        self,
        project_id: str,
        scan_id: str
    ) -> ComparisonResult:
        """Compare a scan with the latest scan for the project"""
        latest_scan = await self._get_latest_scan(project_id)
        if not latest_scan:
            raise ValueError("No scans found for project")

        return await self.compare_scans(scan_id, latest_scan.scan_id)

    async def compare_branches(
        self,
        project_id: str,
        base_branch: str,
        compare_branch: str
    ) -> ComparisonResult:
        """Compare latest scans from two branches"""
        base_scan = await self._get_latest_scan_for_branch(project_id, base_branch)
        compare_scan = await self._get_latest_scan_for_branch(project_id, compare_branch)
        
        if not base_scan or not compare_scan:
            raise ValueError("Scans not found for one or both branches")

        return await self.compare_scans(base_scan.scan_id, compare_scan.scan_id)

    async def get_remediation_progress(
        self,
        project_id: str,
        days: int = 30
    ) -> Dict[str, Any]:
        """
        Get remediation progress over time.
        Shows how many vulnerabilities were fixed vs introduced per period.
        """
        scans = await self._get_scans_for_period(project_id, days)
        
        if len(scans) < 2:
            return {
                "message": "Need at least 2 scans to calculate progress",
                "scans_available": len(scans)
            }

        # Compare consecutive scans
        progress_data = []
        total_fixed = 0
        total_new = 0
        
        for i in range(1, len(scans)):
            base = scans[i - 1]
            compare = scans[i]
            
            comparison = await self.compare_scans(base.scan_id, compare.scan_id)
            
            progress_data.append({
                "date": compare.timestamp.isoformat(),
                "scan_id": compare.scan_id,
                "fixed": comparison.fixed_count,
                "new": comparison.new_count,
                "reintroduced": comparison.reintroduced_count,
                "net_change": comparison.net_change,
                "total_findings": compare.total_findings
            })
            
            total_fixed += comparison.fixed_count
            total_new += comparison.new_count

        # Calculate overall metrics
        first_scan = scans[0]
        last_scan = scans[-1]
        
        return {
            "period_start": first_scan.timestamp.isoformat(),
            "period_end": last_scan.timestamp.isoformat(),
            "total_scans": len(scans),
            "total_fixed": total_fixed,
            "total_new": total_new,
            "net_reduction": total_fixed - total_new,
            "starting_findings": first_scan.total_findings,
            "current_findings": last_scan.total_findings,
            "reduction_percentage": (
                (first_scan.total_findings - last_scan.total_findings) / 
                first_scan.total_findings * 100
            ) if first_scan.total_findings > 0 else 0,
            "progress": progress_data
        }

    async def get_fix_velocity(
        self,
        project_id: str,
        severity: Optional[str] = None
    ) -> Dict[str, Any]:
        """Calculate fix velocity metrics"""
        # Get historical fix data
        fixes = await self._get_fix_history(project_id, severity)
        
        if not fixes:
            return {"message": "No fix data available"}

        # Calculate metrics
        fix_times = [f["time_to_fix_hours"] for f in fixes if f.get("time_to_fix_hours")]
        
        if not fix_times:
            return {"message": "Insufficient data for velocity calculation"}

        import statistics
        
        avg_time = statistics.mean(fix_times)
        median_time = statistics.median(fix_times)
        
        # Group by severity
        by_severity = defaultdict(list)
        for f in fixes:
            if f.get("time_to_fix_hours"):
                by_severity[f["severity"]].append(f["time_to_fix_hours"])

        severity_metrics = {}
        for sev, times in by_severity.items():
            severity_metrics[sev] = {
                "avg_hours": statistics.mean(times),
                "median_hours": statistics.median(times),
                "count": len(times)
            }

        return {
            "overall": {
                "avg_hours": avg_time,
                "median_hours": median_time,
                "total_fixed": len(fix_times)
            },
            "by_severity": severity_metrics,
            "trend": "improving" if avg_time < 48 else "needs_attention"
        }

    async def generate_comparison_report(
        self,
        comparison: ComparisonResult
    ) -> Dict[str, Any]:
        """Generate a detailed comparison report"""
        return {
            "report_type": "scan_comparison",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "base_scan": {
                "id": comparison.base_scan.scan_id,
                "timestamp": comparison.base_scan.timestamp.isoformat(),
                "branch": comparison.base_scan.branch,
                "commit": comparison.base_scan.commit_sha,
                "total_findings": comparison.base_scan.total_findings
            },
            "compare_scan": {
                "id": comparison.compare_scan.scan_id,
                "timestamp": comparison.compare_scan.timestamp.isoformat(),
                "branch": comparison.compare_scan.branch,
                "commit": comparison.compare_scan.commit_sha,
                "total_findings": comparison.compare_scan.total_findings
            },
            "summary": {
                "fixed": comparison.fixed_count,
                "new": comparison.new_count,
                "unchanged": comparison.unchanged_count,
                "reintroduced": comparison.reintroduced_count,
                "modified": comparison.modified_count,
                "net_change": comparison.net_change,
                "improvement_score": comparison.improvement_score
            },
            "severity_breakdown": {
                "fixed": comparison.fixed_by_severity,
                "new": comparison.new_by_severity
            },
            "details": {
                "fixed": [
                    self._format_finding_change(fc) 
                    for fc in comparison.fixed
                ],
                "new": [
                    self._format_finding_change(fc)
                    for fc in comparison.new
                ],
                "reintroduced": [
                    self._format_finding_change(fc)
                    for fc in comparison.reintroduced
                ],
                "modified": [
                    self._format_finding_change(fc)
                    for fc in comparison.modified
                ]
            },
            "analysis": {
                "summary": comparison.summary,
                "highlights": comparison.highlights,
                "recommendations": comparison.recommendations
            }
        }

    # ============ Private Methods ============

    async def _load_scan(self, scan_id: str) -> Optional[ScanSummary]:
        """Load scan summary from database"""
        try:
            # Try finding by ObjectId first
            from bson import ObjectId
            if ObjectId.is_valid(scan_id):
                report = await ScanReport.get(ObjectId(scan_id))
                if report:
                    return self._scan_report_to_summary(report)
        except Exception:
            # Best-effort operation; a recoverable failure must not mask the primary result.
            _ = None

        # Fall back to finding by scan_id field
        report = await ScanReport.find_one({"scan_id": scan_id})
        if report:
            return self._scan_report_to_summary(report)

        return None

    def _scan_report_to_summary(self, report: ScanReport) -> ScanSummary:
        """Convert ScanReport to ScanSummary"""
        severity_counts = report.findings_by_severity or {}
        scanners = set()
        for result in report.scan_results or []:
            if result.scanner:
                scanners.add(result.scanner.value)

        duration = None
        if report.started_at and report.completed_at:
            duration = (report.completed_at - report.started_at).total_seconds()

        return ScanSummary(
            scan_id=report.scan_id,
            timestamp=report.completed_at or report.started_at or datetime.now(timezone.utc),
            project_id=report.project_id or "",
            branch=report.git_metadata.branch if report.git_metadata else None,
            commit_sha=report.git_metadata.commit_hash if report.git_metadata else None,
            total_findings=report.total_findings or 0,
            critical=severity_counts.get("critical", 0),
            high=severity_counts.get("high", 0),
            medium=severity_counts.get("medium", 0),
            low=severity_counts.get("low", 0),
            info=severity_counts.get("info", 0),
            scanners_used=list(scanners),
            duration_seconds=duration,
        )

    async def _load_findings(self, scan_id: str) -> List[Finding]:
        """Load findings from a scan"""
        try:
            from bson import ObjectId
            if ObjectId.is_valid(scan_id):
                report = await ScanReport.get(ObjectId(scan_id))
                if report:
                    return self._scan_report_to_findings(report)
        except Exception:
            # Best-effort operation; a recoverable failure must not mask the primary result.
            _ = None

        report = await ScanReport.find_one({"scan_id": scan_id})
        if report:
            return self._scan_report_to_findings(report)

        return []

    def _scan_report_to_findings(self, report: ScanReport) -> List[Finding]:
        """Convert ScanReport findings to internal Finding objects"""
        findings = []
        for result in report.scan_results or []:
            for vf in result.findings or []:
                # Handle severity - could be SeverityLevel enum or mock with .value
                severity = vf.severity
                if hasattr(severity, "value") and not isinstance(severity, FindingSeverity):
                    severity = FindingSeverity(severity.value)
                
                finding = Finding(
                    id=vf.id,
                    rule_id=vf.rule_id,
                    title=vf.title,
                    description=vf.description or "",
                    severity=severity,
                    file_path=vf.file_path,
                    line_start=vf.line_start or 0,
                    line_end=vf.line_end,
                    code_snippet=vf.code_snippet,
                    scanner=vf.scanner.value if vf.scanner else "",
                    category=vf.owasp_category or "",
                    cwe_ids=vf.cwe_id and [vf.cwe_id] or [],
                    remediation=vf.remediation,
                    metadata=vf.metadata or {},
                )
                findings.append(finding)
        return findings

    async def _get_latest_scan(self, project_id: str) -> Optional[ScanSummary]:
        """Get the latest scan for a project"""
        report = await ScanReport.find(
            {"project_id": project_id, "status": ScanStatus.COMPLETED}
        ).sort("-completed_at").first_or_none()
        if report:
            return self._scan_report_to_summary(report)
        return None

    async def _get_latest_scan_for_branch(
        self, 
        project_id: str,
        branch: str
    ) -> Optional[ScanSummary]:
        """Get latest scan for a specific branch"""
        report = await ScanReport.find(
            {
                "project_id": project_id,
                "status": ScanStatus.COMPLETED,
                "git_metadata.branch": branch
            }
        ).sort("-completed_at").first_or_none()
        if report:
            return self._scan_report_to_summary(report)
        return None

    async def _get_scans_for_period(
        self,
        project_id: str,
        days: int
    ) -> List[ScanSummary]:
        """Get all scans for a project in the given period"""
        start_date = datetime.now(timezone.utc) - timedelta(days=days)
        
        reports = await ScanReport.find(
            {
                "project_id": project_id,
                "status": ScanStatus.COMPLETED,
                "completed_at": {"$gte": start_date}
            }
        ).sort("+completed_at").to_list()
        
        return [self._scan_report_to_summary(r) for r in reports]

    async def _get_historical_fixed(
        self,
        project_id: str,
        before_date: datetime
    ) -> Set[str]:
        """Get fingerprints of historically fixed findings"""
        # Query scans before the date and compute fixed fingerprints
        # For now, return empty set; future enhancement can build a fix index
        return set()

    async def _get_fix_history(
        self,
        project_id: str,
        severity: Optional[str]
    ) -> List[Dict[str, Any]]:
        """Get fix history for velocity calculation by comparing consecutive scans"""
        scans = await self._get_scans_for_period(project_id, 90)  # Look at 90 days
        
        if len(scans) < 2:
            return []

        fixes = []
        for i in range(1, len(scans)):
            base = scans[i - 1]
            compare = scans[i]
            
            comparison = await self.compare_scans(base.scan_id, compare.scan_id)
            
            for fc in comparison.fixed:
                fixes.append({
                    "severity": fc.finding.severity.value,
                    "time_to_fix_hours": (compare.timestamp - base.timestamp).total_seconds() / 3600,
                    "fixed_at": compare.timestamp.isoformat(),
                    "rule_id": fc.finding.rule_id,
                    "file_path": fc.finding.file_path,
                })
            for fc in comparison.reintroduced:
                fixes.append({
                    "severity": fc.finding.severity.value,
                    "time_to_fix_hours": (compare.timestamp - base.timestamp).total_seconds() / 3600,
                    "fixed_at": compare.timestamp.isoformat(),
                    "rule_id": fc.finding.rule_id,
                    "file_path": fc.finding.file_path,
                })
        
        if severity:
            fixes = [f for f in fixes if f["severity"] == severity]
        
        return fixes

    def _count_by_severity(self, changes: List[FindingChange]) -> Dict[str, int]:
        """Count changes by severity"""
        counts = defaultdict(int)
        for change in changes:
            counts[change.finding.severity.value] += 1
        return dict(counts)

    def _calculate_improvement_score(
        self,
        fixed: List[FindingChange],
        new: List[FindingChange],
        reintroduced: List[FindingChange]
    ) -> float:
        """Calculate improvement score based on severity-weighted changes"""
        severity_weights = {
            "critical": 10,
            "high": 5,
            "medium": 2,
            "low": 1,
            "info": 0.5
        }
        
        fixed_score = sum(severity_weights.get(f.finding.severity.value, 1) for f in fixed)
        new_score = sum(severity_weights.get(n.finding.severity.value, 1) for n in new)
        reintroduced_score = sum(severity_weights.get(r.finding.severity.value, 1) * 1.5 for r in reintroduced)
        
        return round(fixed_score - new_score - reintroduced_score, 1)

    def _generate_summary(
        self,
        fixed: List[FindingChange],
        new: List[FindingChange],
        reintroduced: List[FindingChange],
        modified: List[FindingChange]
    ) -> str:
        """Generate human-readable summary"""
        if not fixed and not new and not reintroduced and not modified:
            return "No changes detected between scans."
        
        parts = []
        if fixed:
            parts.append(f"{len(fixed)} vulnerabilities fixed")
        if new:
            parts.append(f"{len(new)} new vulnerabilities found")
        if reintroduced:
            parts.append(f"{len(reintroduced)} previously fixed vulnerabilities reintroduced")
        if modified:
            parts.append(f"{len(modified)} vulnerabilities changed severity")
        
        if len(fixed) > len(new) + len(reintroduced):
            return f"Security posture improved: {', '.join(parts)}"
        elif len(new) + len(reintroduced) > len(fixed):
            return f"Security posture degraded: {', '.join(parts)}"
        else:
            return f"Security posture stable: {', '.join(parts)}"

    def _generate_highlights(
        self,
        fixed: List[FindingChange],
        new: List[FindingChange],
        reintroduced: List[FindingChange],
        modified: List[FindingChange]
    ) -> List[str]:
        """Generate key highlights from comparison"""
        highlights = []
        
        if fixed:
            critical_fixed = [f for f in fixed if f.finding.severity.value == "critical"]
            if critical_fixed:
                highlights.append(f"Fixed {len(critical_fixed)} critical vulnerabilities")
        
        if new:
            critical_new = [n for n in new if n.finding.severity.value == "critical"]
            if critical_new:
                highlights.append(f"CRITICAL: {len(critical_new)} new critical vulnerabilities")
        
        if reintroduced:
            highlights.append(f"ALERT: {len(reintroduced)} vulnerabilities reintroduced")
        
        if modified:
            critical_escalated = [
                m for m in modified 
                if m.severity_change and m.severity_change[1] == "critical"
            ]
            if critical_escalated:
                highlights.append(f"{len(critical_escalated)} findings escalated to critical")
        
        return highlights[:5]

    def _generate_recommendations(
        self,
        new: List[FindingChange],
        reintroduced: List[FindingChange]
    ) -> List[str]:
        """Generate actionable recommendations"""
        recommendations = []
        
        if new:
            critical_new = [n for n in new if n.finding.severity.value == "critical"]
            high_new = [n for n in new if n.finding.severity.value == "high"]
            if critical_new:
                recommendations.append(f"Immediately address {len(critical_new)} new critical vulnerabilities")
            if high_new:
                recommendations.append(f"Prioritize remediation of {len(high_new)} new high-severity vulnerabilities")
        
        if reintroduced:
            recommendations.append(
                f"Investigate {len(reintroduced)} reintroduced vulnerabilities - "
                "review recent changes and CI/CD pipeline"
            )
        
        if not recommendations:
            recommendations.append("Continue regular security scanning and monitoring")
        
        return recommendations[:5]

    def _format_finding_change(self, fc: FindingChange) -> Dict[str, Any]:
        """Format a finding change for API response"""
        return {
            "id": fc.finding.id,
            "rule_id": fc.finding.rule_id,
            "title": fc.finding.title,
            "severity": fc.finding.severity.value,
            "file_path": fc.finding.file_path,
            "line_start": fc.finding.line_start,
            "line_end": fc.finding.line_end,
            "scanner": fc.finding.scanner,
            "change_type": fc.change_type.value,
            "previous_severity": fc.severity_change[0] if fc.severity_change else None,
            "notes": fc.notes,
        }


# Singleton instance
_scan_comparison_service: Optional[ScanComparisonService] = None


def get_scan_comparison_service(db=None) -> ScanComparisonService:
    """Get scan comparison service instance"""
    global _scan_comparison_service
    if _scan_comparison_service is None:
        _scan_comparison_service = ScanComparisonService(db)
    return _scan_comparison_service
