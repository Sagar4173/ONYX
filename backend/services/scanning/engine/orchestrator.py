"""
Scan Orchestrator
=================

Main orchestration engine for coordinating multiple security scanners.
"""

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from utils.datetime_utils import utc_now

from onyx_cli.scrub import scrub_text

from ..base.config import ScanConfig
from ..base.exceptions import ScannerError, ScanTimeoutError
from ..base.models import (
    Finding,
    ScanMetrics,
    ScannerType,
    ScanResult,
    ScanType,
    Severity,
)
from ..scanners import (
    AIAppScanner,
    BanditScanner,
    BaseScanner,
    CheckovScanner,
    CodeQLScanner,
    DependencyGovernanceScanner,
    DetectSecretsScanner,
    GitLeaksScanner,
    LynisScanner,
    NucleiScanner,
    SafetyScanner,
    SemgrepScanner,
    SopsScanner,
    TrivyScanner,
    ZAPScanner,
)
from .suppression import SuppressionEngine

logger = logging.getLogger(__name__)

_SCANNER_ALIASES = {
    "ai": "ai-app",
    "git-leaks": "gitleaks",
    "owasp-zap": "zap",
}

SKIP_DISABLED = "disabled by scanner configuration"
SKIP_NOT_ENABLED = "not enabled by scanner configuration"
SKIP_UNAVAILABLE = "not available or not installed"
SKIP_NO_TARGET_URL = "no target URL provided"


def _normalize_scanner_name(name: str) -> str:
    value = str(name).strip().lower().replace("_", "-")
    return _SCANNER_ALIASES.get(value, value)


@dataclass
class ScanRequest:
    """Request for a security scan."""
    target: str
    scan_types: List[ScanType]
    scan_id: Optional[str] = None
    options: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        if not self.scan_id:
            self.scan_id = str(uuid.uuid4())


class ScanOrchestrator:
    """
    Main orchestration engine for security scanning.
    
    Coordinates multiple scanners, manages scan lifecycle,
    and aggregates results.
    
    Usage:
        orchestrator = ScanOrchestrator(config)
        result = await orchestrator.run_scan(request)
    """
    
    def __init__(self, config: ScanConfig = None):
        self.config = config or ScanConfig()
        self.suppression_engine = SuppressionEngine()
        
        # Initialize scanners
        self._scanners: Dict[ScanType, List[BaseScanner]] = {}
        self._initialize_scanners()

        # Named shortcuts used by the advanced scanning routes.
        self.codeql_scanner = self._named_scanner(ScanType.SAST, "codeql")
        self.checkov_scanner = self._named_scanner(ScanType.IAC, "checkov")
        self.zap_scanner = self._named_scanner(ScanType.DAST, "zap")
        self.nuclei_scanner = self._named_scanner(ScanType.DAST, "nuclei")
        
        # Track active scans
        self._active_scans: Dict[str, Dict[str, Any]] = {}

    def _named_scanner(
        self, scan_type: ScanType, scanner_name: str
    ) -> Optional[BaseScanner]:
        """Return the configured scanner instance with the requested name."""
        for scanner in self._scanners.get(scan_type, []):
            if scanner.SCANNER_NAME == scanner_name:
                return scanner
        return None
    
    def _initialize_scanners(self):
        """Initialize all available scanners."""
        # Create shared scanner instances to avoid duplicates
        trivy_scanner = TrivyScanner(self.config)  # Shared for Container and SCA
        
        # DAST scanners
        self._scanners[ScanType.DAST] = [
            ZAPScanner(self.config),
            NucleiScanner(self.config)
        ]
        
        # SAST scanners
        self._scanners[ScanType.SAST] = [
            CodeQLScanner(self.config),
            BanditScanner(self.config),
            SemgrepScanner(self.config),
            AIAppScanner(self.config),
        ]
        
        # IaC scanners
        self._scanners[ScanType.IAC] = [
            CheckovScanner(self.config),
            LynisScanner(self.config)
        ]
        
        # Container scanners
        self._scanners[ScanType.CONTAINER] = [
            trivy_scanner  # Reuse shared instance
        ]
        
        # Secrets scanners
        self._scanners[ScanType.SECRETS] = [
            GitLeaksScanner(self.config),
            DetectSecretsScanner(self.config),
            SopsScanner(self.config),
        ]
        
        # SCA scanners (Trivy handles both container and dependency scanning)
        self._scanners[ScanType.SCA] = [
            SafetyScanner(self.config),
            DependencyGovernanceScanner(self.config),
            trivy_scanner  # Reuse shared instance for SCA
        ]
    
    async def run_scan(self, request: ScanRequest) -> ScanResult:
        """
        Execute a comprehensive security scan.
        
        Args:
            request: Scan request with target and options
            
        Returns:
            ScanResult with all findings and metrics
        """
        scan_id = request.scan_id
        start_time = utc_now()
        scanners_skipped: List[str] = []
        skip_reasons: Dict[str, str] = {}
        
        logger.info(f"Starting scan {scan_id} for target: {request.target}")
        
        # Track active scan
        self._active_scans[scan_id] = {
            "status": "running",
            "start_time": start_time,
            "target": request.target
        }
        
        try:
            # Collect scanners to run, honoring configuration selection first.
            requested_scanners = self._all_scanners_for_types(request.scan_types)
            scanners_to_run, skip_reasons = self._select_scanners(
                requested_scanners
            )

            # Check scanner availability
            available_scanners = await self._check_scanner_availability(scanners_to_run)
            available_names = {scanner.SCANNER_NAME for scanner in available_scanners}
            for scanner in scanners_to_run:
                if scanner.SCANNER_NAME not in available_names:
                    skip_reasons[scanner.SCANNER_NAME] = SKIP_UNAVAILABLE
            scanners_skipped = [
                scanner.SCANNER_NAME
                for scanner in requested_scanners
                if scanner.SCANNER_NAME in skip_reasons
            ]
            
            if not available_scanners:
                raise ScannerError("No scanners available for requested scan types")
            
            # Run scans in parallel
            scan_report: Dict[str, Any] = {
                "ran": False,
                "used": [],
                "errors": [],
                "outcomes": {},
            }
            all_findings = await self._run_parallel_scans(
                available_scanners, 
                request.target, 
                scan_id,
                request.options,
                report=scan_report,
            )
            
            # Apply suppressions
            if self.suppression_engine:
                all_findings = self.suppression_engine.apply(all_findings)
            
            # Deduplicate findings
            unique_findings = self._deduplicate_findings(all_findings)
            
            # Calculate metrics
            end_time = utc_now()
            metrics = self._calculate_metrics(unique_findings, start_time, end_time)
            if scan_report.get("ran"):
                scanners_used = list(scan_report.get("used", []))
                scanner_errors = list(scan_report.get("errors", []))
                raw_outcomes = scan_report.get("outcomes") or {}
            else:
                # Preserve compatibility with callers/tests that stub the runner.
                scanners_used = [s.SCANNER_NAME for s in available_scanners]
                scanner_errors = []
                raw_outcomes = {}
            scanner_outcomes = self._ensure_scanner_outcomes(
                scanners_used,
                scanner_errors,
                raw_outcomes,
                metrics.findings_by_source,
            )

            failed_all = bool(scanner_errors) and not scanners_used
            partial = bool(scanner_errors) and bool(scanners_used)
            if failed_all:
                status = "failed"
            elif partial:
                status = "partial"
            else:
                status = "completed"
            if failed_all:
                error_message = (
                    f"All requested scanners failed: {len(scanner_errors)} error(s)"
                )
            elif partial:
                error_message = (
                    f"Some scanners failed: {len(scanner_errors)} error(s)"
                )
            else:
                error_message = None
            
            # Build result
            result = ScanResult(
                scanner=self._scanner_type_for(scanners_used or [s.SCANNER_NAME for s in available_scanners]),
                target=request.target,
                scan_id=scan_id,
                duration_seconds=metrics.scan_duration_seconds,
                findings=[finding.to_scan_finding() for finding in unique_findings],
                status=status,
                error_message=error_message,
                metadata={
                    "scanners_used": scanners_used,
                    "scanners_skipped": scanners_skipped,
                    "skip_reasons": skip_reasons,
                    "scanner_errors": scanner_errors,
                    "scanner_outcomes": scanner_outcomes,
                    "findings_by_severity": metrics.findings_by_severity,
                    "findings_by_source": metrics.findings_by_source,
                },
            )
            
            self._active_scans[scan_id]["status"] = result.status
            
            logger.info(
                f"Scan {scan_id} completed: {len(unique_findings)} findings "
                f"in {metrics.scan_duration_seconds:.2f}s"
            )
            
            return result
            
        except Exception as e:
            self._active_scans[scan_id]["status"] = "failed"
            self._active_scans[scan_id]["error"] = str(e)
            logger.error(f"Scan {scan_id} failed: {e}")
            
            return ScanResult(
                scanner=self._scanner_type_for(
                    [scanner.SCANNER_NAME for scanner in self._get_scanners_for_types(request.scan_types)]
                ),
                target=request.target,
                scan_id=scan_id,
                duration_seconds=max(
                    0.0, (utc_now() - start_time).total_seconds()
                ),
                findings=[],
                status="failed",
                error_message=str(e),
                metadata={
                    "scanners_used": [],
                    "scanners_skipped": scanners_skipped,
                    "skip_reasons": skip_reasons,
                    "scanner_errors": [str(e)],
                    "scanner_outcomes": {},
                    "findings_by_severity": {},
                    "findings_by_source": {},
                },
            )
        
        finally:
            # Cleanup
            if scan_id in self._active_scans:
                del self._active_scans[scan_id]
    
    async def run_quick_scan(self, target: str, scan_id: str = None) -> ScanResult:
        """Run a quick scan with essential scanners only."""
        request = ScanRequest(
            target=target,
            scan_types=[ScanType.SAST, ScanType.SECRETS],
            scan_id=scan_id,
            options={"quick": True}
        )
        return await self.run_scan(request)
    
    async def run_full_scan(self, target: str, scan_id: str = None) -> ScanResult:
        """Run a comprehensive scan with all scanner types."""
        request = ScanRequest(
            target=target,
            scan_types=list(ScanType),
            scan_id=scan_id,
            options={"full": True}
        )
        return await self.run_scan(request)

    async def scan_repository(
        self,
        repository_path: str,
        target_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Scan a cloned repository and return an API-ready report mapping.

        Local scanners (SAST, secrets, IaC, SCA, container) run against the
        repository path. DAST scanners run only when a target URL is supplied,
        because they need a reachable service rather than source files.
        """
        scan_id = str(uuid.uuid4())
        start_time = utc_now()

        repository_types = [
            ScanType.SAST,
            ScanType.SECRETS,
            ScanType.IAC,
            ScanType.SCA,
            ScanType.CONTAINER,
        ]
        repository_all = self._unique_scanners(
            self._all_scanners_for_types(repository_types)
        )
        dast_all = self._unique_scanners(
            self._all_scanners_for_types([ScanType.DAST])
        )
        repository_scanners, skip_reasons = self._select_scanners(repository_all)
        dast_configured, dast_skip_reasons = self._select_scanners(dast_all)
        skip_reasons.update(dast_skip_reasons)
        if target_url:
            dast_scanners = dast_configured
        else:
            dast_scanners = []
            for scanner in dast_configured:
                skip_reasons[scanner.SCANNER_NAME] = SKIP_NO_TARGET_URL

        available_repository = await self._check_scanner_availability(
            repository_scanners
        )
        available_dast = (
            await self._check_scanner_availability(dast_scanners)
            if dast_scanners
            else []
        )
        repo_names = {scanner.SCANNER_NAME for scanner in available_repository}
        dast_names = {scanner.SCANNER_NAME for scanner in available_dast}
        for scanner in repository_scanners:
            if scanner.SCANNER_NAME not in repo_names:
                skip_reasons[scanner.SCANNER_NAME] = SKIP_UNAVAILABLE
        for scanner in dast_scanners:
            if scanner.SCANNER_NAME not in dast_names:
                skip_reasons[scanner.SCANNER_NAME] = SKIP_UNAVAILABLE
        ordered = repository_all + dast_all
        scanners_skipped = [
            scanner.SCANNER_NAME
            for scanner in ordered
            if scanner.SCANNER_NAME in skip_reasons
        ]
        scanners_skipped = list(dict.fromkeys(scanners_skipped))

        findings: List[Finding] = []
        scanners_used: List[str] = []
        scanner_errors: List[str] = []
        scanner_outcomes: Dict[str, Dict[str, Any]] = {}
        if available_repository:
            repo_report: Dict[str, Any] = {
                "ran": False,
                "used": [],
                "errors": [],
                "outcomes": {},
            }
            findings.extend(
                await self._run_parallel_scans(
                    available_repository, repository_path, scan_id, {}, report=repo_report
                )
            )
            if repo_report.get("ran"):
                scanners_used.extend(repo_report["used"])
                scanner_errors.extend(repo_report["errors"])
                scanner_outcomes.update(repo_report.get("outcomes") or {})
            else:
                scanners_used.extend(
                    scanner.SCANNER_NAME for scanner in available_repository
                )
        if available_dast and target_url:
            dast_report: Dict[str, Any] = {
                "ran": False,
                "used": [],
                "errors": [],
                "outcomes": {},
            }
            findings.extend(
                await self._run_parallel_scans(
                    available_dast, target_url, scan_id, {}, report=dast_report
                )
            )
            if dast_report.get("ran"):
                scanners_used.extend(dast_report["used"])
                scanner_errors.extend(dast_report["errors"])
                scanner_outcomes.update(dast_report.get("outcomes") or {})
            else:
                scanners_used.extend(scanner.SCANNER_NAME for scanner in available_dast)

        suppressed_count = 0
        if self.suppression_engine:
            findings = self.suppression_engine.apply(findings)
            suppressed_count = len(self.suppression_engine.get_suppressed())

        unique_findings = self._deduplicate_findings(findings)
        findings_by_source = self._count_findings_by_source(unique_findings)
        scanner_outcomes = self._ensure_scanner_outcomes(
            scanners_used,
            scanner_errors,
            scanner_outcomes,
            findings_by_source,
        )
        if scanner_errors and not scanners_used:
            status = "failed"
        elif scanner_errors:
            status = "partial"
        else:
            status = "completed"
        end_time = utc_now()

        return {
            "scan_id": scan_id,
            "scan_type": "comprehensive",
            "repository_path": repository_path,
            "target_url": target_url,
            "findings": [finding.to_dict() for finding in unique_findings],
            "summary": self._build_findings_summary(
                unique_findings, suppressed_count
            ),
            "scanners": findings_by_source,
            "scanners_used": scanners_used,
            "scanners_skipped": scanners_skipped,
            "skip_reasons": skip_reasons,
            "scanner_errors": scanner_errors,
            "scanner_outcomes": scanner_outcomes,
            "status": status,
            "duration": max(0.0, (end_time - start_time).total_seconds()),
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
        }

    def _unique_scanners(
        self, scanners: List[BaseScanner]
    ) -> List[BaseScanner]:
        """Keep the first instance of each scanner name."""
        unique: List[BaseScanner] = []
        seen = set()
        for scanner in scanners:
            if scanner.SCANNER_NAME not in seen:
                unique.append(scanner)
                seen.add(scanner.SCANNER_NAME)
        return unique

    def _build_findings_summary(
        self, findings: List[Finding], suppressed_count: int = 0
    ) -> Dict[str, Any]:
        """Build the summary shape consumed by the advanced scanning API."""
        summary: Dict[str, Any] = {
            "total_findings": len(findings) + suppressed_count,
            "active_findings": len(findings),
            "suppressed_findings": suppressed_count,
            "by_severity": {
                severity: 0
                for severity in ("critical", "high", "medium", "low", "info")
            },
            "by_scanner": {},
            "by_scan_type": {},
        }
        for finding in findings:
            severity = getattr(finding.severity, "value", str(finding.severity))
            summary["by_severity"][severity] = (
                summary["by_severity"].get(severity, 0) + 1
            )
            summary["by_scanner"][finding.source] = (
                summary["by_scanner"].get(finding.source, 0) + 1
            )
            scan_type = getattr(
                finding.scan_type, "value", str(finding.scan_type)
            )
            summary["by_scan_type"][scan_type] = (
                summary["by_scan_type"].get(scan_type, 0) + 1
            )
        return summary

    def _count_findings_by_source(
        self, findings: List[Finding]
    ) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for finding in findings:
            counts[finding.source] = counts.get(finding.source, 0) + 1
        return counts

    def _scanner_type_for(
        self, scanner_names: List[str]
    ) -> ScannerType:
        """Map a scanner name to the report enum, defaulting to Semgrep."""
        if not scanner_names:
            return ScannerType.SEMGREP
        first = str(scanner_names[0]).strip().lower()
        aliases = {
            "zap": ScannerType.OWASP_ZAP,
            "detect-secrets": ScannerType.DETECT_SECRETS,
            "dependency-governance": ScannerType.DEPENDENCY_GOVERNANCE,
            "ai": ScannerType.AI_APP,
            "gitleaks": ScannerType.GITLEAKS,
        }
        if first in aliases:
            return aliases[first]
        for scanner_type in ScannerType:
            if (
                scanner_type.value.lower() == first
                or scanner_type.value.lower().replace("_", "-") == first
            ):
                return scanner_type
        return ScannerType.SEMGREP
    
    def _all_scanners_for_types(
        self, scan_types: List[ScanType]
    ) -> List[BaseScanner]:
        """Return every configured scanner for the requested scan types."""
        scanners = []
        seen = set()

        for scan_type in scan_types:
            for scanner in self._scanners.get(scan_type, []):
                # Avoid duplicates (e.g., Trivy appears in multiple categories)
                scanner_key = f"{scanner.SCANNER_NAME}"
                if scanner_key not in seen:
                    scanners.append(scanner)
                    seen.add(scanner_key)

        return scanners

    def _select_scanners(
        self, scanners: List[BaseScanner]
    ) -> tuple[List[BaseScanner], Dict[str, str]]:
        """Apply enabled/disabled scanner configuration and record skip reasons."""
        enabled = {
            _normalize_scanner_name(name)
            for name in (self.config.enabled_scanners or [])
        }
        disabled = {
            _normalize_scanner_name(name)
            for name in (self.config.disabled_scanners or [])
        }
        selected: List[BaseScanner] = []
        skip_reasons: Dict[str, str] = {}
        for scanner in scanners:
            name = scanner.SCANNER_NAME
            normalized = _normalize_scanner_name(name)
            if normalized in disabled:
                skip_reasons[name] = SKIP_DISABLED
            elif enabled and normalized not in enabled:
                skip_reasons[name] = SKIP_NOT_ENABLED
            else:
                selected.append(scanner)
        return selected, skip_reasons

    def _get_scanners_for_types(self, scan_types: List[ScanType]) -> List[BaseScanner]:
        """Get scanners for the requested scan types after config selection."""
        selected, _ = self._select_scanners(
            self._all_scanners_for_types(scan_types)
        )
        return selected
    
    async def _check_scanner_availability(
        self, 
        scanners: List[BaseScanner]
    ) -> List[BaseScanner]:
        """Check which scanners are available (concurrently)."""
        available = []
        
        async def _check_one(scanner: BaseScanner) -> Optional[BaseScanner]:
            try:
                is_available = await scanner.is_available()
                if is_available:
                    logger.debug(f"Scanner {scanner.SCANNER_NAME} is available")
                    return scanner
                else:
                    logger.warning(f"Scanner {scanner.SCANNER_NAME} is not available")
                    return None
            except Exception as e:
                logger.warning(f"Scanner {scanner.SCANNER_NAME} availability check failed: {e}")
                return None
        
        # Run all availability checks concurrently
        results = await asyncio.gather(
            *[_check_one(scanner) for scanner in scanners],
            return_exceptions=True
        )
        
        for scanner, result in zip(scanners, results):
            if result is scanner:
                available.append(scanner)
        
        return available
    
    async def _run_parallel_scans(
        self,
        scanners: List[BaseScanner],
        target: str,
        scan_id: str,
        options: Dict[str, Any],
        report: Optional[Dict[str, Any]] = None,
    ) -> List[Finding]:
        """Run multiple scanners in parallel using asyncio.gather."""
        if report is None:
            report = {"ran": False, "used": [], "errors": [], "outcomes": {}}
        outcomes = report.setdefault("outcomes", {})

        async def _run_one(scanner: BaseScanner) -> tuple:
            """Run a single scanner and return (name, findings, error, duration)."""
            started = time.perf_counter()
            try:
                findings = await self._run_scanner_with_timeout(
                    scanner, target, scan_id, options
                )
                duration = max(0.0, time.perf_counter() - started)
                logger.info(f"{scanner.SCANNER_NAME}: Found {len(findings)} findings")
                return (scanner.SCANNER_NAME, list(findings), None, duration)
            except ScanTimeoutError as exc:
                duration = max(0.0, time.perf_counter() - started)
                safe_error = scrub_text(str(exc), limit=300) or type(exc).__name__
                logger.warning(f"{scanner.SCANNER_NAME}: Scan timed out")
                return (
                    scanner.SCANNER_NAME,
                    [],
                    f"{scanner.SCANNER_NAME}: {safe_error}",
                    duration,
                )
            except Exception as e:
                duration = max(0.0, time.perf_counter() - started)
                safe_error = scrub_text(str(e), limit=300) or type(e).__name__
                logger.error(f"{scanner.SCANNER_NAME}: Scan failed - {safe_error}")
                return (
                    scanner.SCANNER_NAME,
                    [],
                    f"{scanner.SCANNER_NAME}: {safe_error}",
                    duration,
                )
        
        # Run ALL scanners concurrently with asyncio.gather
        results = await asyncio.gather(
            *[_run_one(scanner) for scanner in scanners],
            return_exceptions=True
        )
        report["ran"] = True
        
        # Collect all findings from successful scans
        all_findings = []
        for scanner, result in zip(scanners, results):
            if isinstance(result, tuple):
                name, findings, error, duration = result
                if error:
                    report["errors"].append(error)
                    outcomes[name] = {
                        "status": "failed",
                        "findings_count": 0,
                        "duration_seconds": float(duration),
                        "error": error,
                    }
                    continue
                report["used"].append(name)
                outcomes[name] = {
                    "status": "completed",
                    "findings_count": len(findings),
                    "duration_seconds": float(duration),
                    "error": None,
                }
                all_findings.extend(findings)
            elif isinstance(result, Exception):
                safe_error = scrub_text(str(result), limit=300) or type(result).__name__
                logger.error(f"Unexpected scanner error: {safe_error}")
                error_text = f"{scanner.SCANNER_NAME}: {safe_error}"
                report["errors"].append(error_text)
                outcomes[scanner.SCANNER_NAME] = {
                    "status": "failed",
                    "findings_count": 0,
                    "duration_seconds": 0.0,
                    "error": error_text,
                }
        
        return all_findings

    def _ensure_scanner_outcomes(
        self,
        scanners_used: List[str],
        scanner_errors: List[str],
        outcomes: Optional[Dict[str, Dict[str, Any]]],
        findings_by_source: Optional[Dict[str, int]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """Return per-scanner outcome metadata, backfilling stubbed runners."""
        normalized: Dict[str, Dict[str, Any]] = {}
        if isinstance(outcomes, dict):
            for name, data in outcomes.items():
                if not isinstance(data, dict):
                    continue
                try:
                    findings_count = int(data.get("findings_count") or 0)
                except (TypeError, ValueError):
                    findings_count = 0
                try:
                    duration = float(data.get("duration_seconds") or 0.0)
                except (TypeError, ValueError):
                    duration = 0.0
                normalized[str(name)] = {
                    "status": str(data.get("status") or "completed"),
                    "findings_count": findings_count,
                    "duration_seconds": duration,
                    "error": data.get("error"),
                }
        source_counts = findings_by_source or {}
        for name in scanners_used:
            if name in normalized:
                continue
            normalized[name] = {
                "status": "completed",
                "findings_count": int(source_counts.get(name, 0)),
                "duration_seconds": 0.0,
                "error": None,
            }
        for error in scanner_errors:
            text = str(error)
            name = text.split(":", 1)[0].strip() if ":" in text else ""
            if name and name not in normalized:
                normalized[name] = {
                    "status": "failed",
                    "findings_count": 0,
                    "duration_seconds": 0.0,
                    "error": text,
                }
        return normalized
    
    async def _run_scanner_with_timeout(
        self,
        scanner: BaseScanner,
        target: str,
        scan_id: str,
        options: Dict[str, Any]
    ) -> List[Finding]:
        """Run a scanner with timeout."""
        timeout = options.get('timeout', self.config.scan_timeout)
        
        try:
            return await asyncio.wait_for(
                scanner.scan(target, scan_id, **options),
                timeout=timeout
            )
        except asyncio.TimeoutError:
            raise ScanTimeoutError(
                scanner_name=scanner.SCANNER_NAME,
                timeout_seconds=timeout,
                message=(
                    f"{scanner.SCANNER_NAME} scan timed out after {timeout}s"
                ),
            )
    
    def _deduplicate_findings(self, findings: List[Finding]) -> List[Finding]:
        """Remove duplicate findings."""
        seen = set()
        unique = []
        
        for finding in findings:
            # Create fingerprint for deduplication
            fingerprint = (
                finding.rule_id,
                finding.location.get("file", ""),
                finding.location.get("line", finding.location.get("line_start", 0)),
                finding.title
            )
            
            if fingerprint not in seen:
                seen.add(fingerprint)
                unique.append(finding)
        
        return unique
    
    def _calculate_metrics(
        self, 
        findings: List[Finding], 
        start_time: datetime,
        end_time: datetime
    ) -> ScanMetrics:
        """Calculate scan metrics."""
        duration = max(0.0, (end_time - start_time).total_seconds())
        
        severity_counts = {sev.value: 0 for sev in Severity}
        for finding in findings:
            severity = getattr(finding.severity, "value", str(finding.severity))
            severity_counts[severity] = severity_counts.get(severity, 0) + 1
        
        source_counts: Dict[str, int] = {}
        for finding in findings:
            source_counts[finding.source] = source_counts.get(finding.source, 0) + 1
        
        return ScanMetrics(
            scan_duration_seconds=duration,
            findings_count=len(findings),
            findings_by_severity=severity_counts,
            findings_by_source=source_counts,
        )
    
    async def get_scanner_status(self) -> Dict[str, Any]:
        """Get status of all configured scanners."""
        status = {}
        
        all_scanners = set()
        for scanners in self._scanners.values():
            for scanner in scanners:
                all_scanners.add(scanner)
        
        for scanner in all_scanners:
            try:
                is_available = await scanner.is_available()
                version = await scanner.get_version() if is_available else "N/A"
                status[scanner.SCANNER_NAME] = {
                    "available": is_available,
                    "version": version,
                    "scan_types": [
                        st.value for st, scanners in self._scanners.items() 
                        if scanner in scanners
                    ]
                }
            except Exception as e:
                status[scanner.SCANNER_NAME] = {
                    "available": False,
                    "error": str(e)
                }
        
        return status
    
    def get_active_scans(self) -> Dict[str, Dict[str, Any]]:
        """Get information about currently active scans."""
        return dict(self._active_scans)
