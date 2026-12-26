"""
Enhanced Scanning Workflow Service
Ensures complete scanning with AI analysis and proper error handling
"""
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional

from models.report import (
    ScanReport,
    ScanResult,
    ScanStatus,
    ScannerType,
    SeverityLevel,
    VulnerabilityFinding,
)
from onyx_cli.scanning.base.models import _source_scanner
from services.ai.ai_processor import get_ai_processor
from services.notifications.notification_service import NotificationService
from services.scanning.base import ScanConfig

# Use new scanner architecture instead of legacy
from services.scanning.engine import ScanOrchestrator
from services.scanning.vulnerability.manager import VulnerabilityManager
from utils.datetime_utils import elapsed_seconds

logger = logging.getLogger(__name__)

_SCANNER_KEY_ALIASES = {
    "ai": "ai-app",
    "ai_app": "ai-app",
    "git_leaks": "gitleaks",
    "owasp-zap": "zap",
    "owasp_zap": "zap",
    "detect_secrets": "detect-secrets",
    "dependency_governance": "dependency-governance",
}


def _normalize_scanner_key(name: Any) -> str:
    value = str(name or "").strip().lower().replace("_", "-")
    return _SCANNER_KEY_ALIASES.get(value, value)


def _default_finding_summary() -> Dict[str, int]:
    return {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "info": 0,
        "total": 0,
    }


def _summarize_findings(findings: List[VulnerabilityFinding]) -> Dict[str, int]:
    summary = _default_finding_summary()
    for finding in findings:
        severity = getattr(finding.severity, "value", str(finding.severity))
        if severity in summary:
            summary[severity] += 1
        summary["total"] += 1
    return summary


def _first_int_value(*values: Any) -> Optional[int]:
    for value in values:
        if value in (None, ""):
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return None


def _strip_scanner_error_prefix(error: Any, scanner_name: str) -> Optional[str]:
    text = str(error or "").strip()
    if not text:
        return None
    prefix = f"{scanner_name}:"
    if text.lower().startswith(prefix.lower()):
        text = text[len(prefix):].strip()
    return text or None


class EnhancedScanningWorkflow:
    """Enhanced scanning workflow with AI analysis and comprehensive reporting"""
    
    def __init__(self):
        # Use new ScanOrchestrator instead of legacy AdvancedScannerEngine
        self.scanner_engine = ScanOrchestrator(ScanConfig())
        self.ai_processor = get_ai_processor()
        self.vuln_manager = VulnerabilityManager()
        self.notification_service = NotificationService()
    
    async def execute_comprehensive_scan(
        self,
        scan_report: ScanReport,
        repository_path: str,
        target_url: Optional[str] = None,
        scan_config: Optional[ScanConfig] = None,
        progress_callback: Optional[Callable[[int, str], Awaitable]] = None
    ) -> ScanReport:
        """
        Execute a comprehensive security scan with AI analysis
        
        Args:
            scan_report: The scan report to update
            repository_path: Local path to the repository
            target_url: Optional target URL for DAST scanning
            scan_config: Optional scanner configuration
            progress_callback: Optional async callback (progress_pct, message)
                invoked as each scan phase starts, enabling live progress UI
        
        Returns:
            Updated scan report with results and AI analysis
        """
        async def _report(pct: int, message: str) -> None:
            if progress_callback:
                try:
                    await progress_callback(pct, message)
                except Exception as e:
                    logger.warning("Progress callback failed: %s", e)

        try:
            logger.info(f"Starting comprehensive scan for {scan_report.project_name}")
            
            # Update scan status
            scan_report.status = ScanStatus.RUNNING
            scan_report.started_at = datetime.now(timezone.utc)
            await scan_report.save()
            await _report(10, "Analyzing repository structure...")
            
            # Phase 1: Repository Analysis
            logger.info("Phase 1: Analyzing repository structure...")
            repo_context = await self._analyze_repository_context(repository_path)
            await _report(30, "Running security scanners...")
            
            # Phase 2: Security Scanning
            logger.info("Phase 2: Running security scanners...")
            scan_results = await self._execute_security_scans(
                repository_path, 
                target_url, 
                scan_config or ScanConfig(),
                scan_report.scan_id
            )
            
            # Update scan report with scan results
            scan_report.scan_results = scan_results
            scan_report.update_summary()
            await scan_report.save()
            await _report(55, "Generating AI analysis...")
            
            # Phase 3: AI Analysis (always run, even if no findings)
            logger.info("Phase 3: Generating AI analysis...")
            ai_analysis = await self._generate_comprehensive_ai_analysis(
                scan_results,
                repo_context,
                scan_report
            )
            scan_report.ai_analysis = ai_analysis
            await _report(65, "Processing vulnerabilities...")
            
            # Phase 4: Vulnerability Management
            logger.info("Phase 4: Processing vulnerabilities...")
            await self._process_vulnerabilities(scan_report, repo_context)
            await _report(75, "Analyzing compliance...")
            
            # Phase 5: Compliance Analysis
            logger.info("Phase 5: Analyzing compliance...")
            compliance_analysis = await self._analyze_compliance(scan_report)
            if compliance_analysis:
                scan_report.metadata["compliance_analysis"] = compliance_analysis
            await _report(85, "Finalizing report...")
            
            # Phase 6: Final Report Generation
            logger.info("Phase 6: Finalizing report...")
            failed_results = [
                result
                for result in scan_results
                if result.status == ScanStatus.FAILED
            ]
            completed_results = [
                result
                for result in scan_results
                if result.status == ScanStatus.COMPLETED
            ]
            if failed_results and completed_results:
                scan_report.status = ScanStatus.PARTIAL
            elif failed_results:
                scan_report.status = ScanStatus.FAILED
            else:
                scan_report.status = ScanStatus.COMPLETED
            if failed_results:
                scan_report.metadata["scanner_failures"] = [
                    {
                        "scanner": getattr(
                            result.scanner, "value", str(result.scanner)
                        ),
                        "error": result.error_message,
                    }
                    for result in failed_results
                ]
            else:
                scan_report.metadata.pop("scanner_failures", None)
            if scan_report.status == ScanStatus.PARTIAL:
                scan_report.metadata["partial_scan"] = True
            else:
                scan_report.metadata.pop("partial_scan", None)
            scan_report.completed_at = datetime.now(timezone.utc)
            scan_report.duration_seconds = elapsed_seconds(
                scan_report.started_at, scan_report.completed_at
            )
            
            # Add enhanced metadata
            scan_report.metadata.update({
                "repository_context": repo_context,
                "scan_workflow_version": "2.0",
                "ai_analysis_generated": True,
                "compliance_analyzed": bool(compliance_analysis),
                "total_scan_phases": 8
            })
            
            await scan_report.save()
            await _report(90, "Updating secret history...")
            
            # Phase 7: Secret History Tracking
            logger.info("Phase 7: Updating secret history...")
            try:
                from services.scanning.secrets.secret_history_service import SecretHistoryService
                await SecretHistoryService().update_from_scan(scan_report)
            except Exception as e:
                logger.warning("Secret history update failed: %s", e)
            await _report(95, "Sending notifications...")
            
            # Phase 8: Notifications
            logger.info("Phase 8: Sending notifications...")
            try:
                await self.notification_service.send_scan_notification(scan_report)
            except Exception as e:
                logger.warning(f"Notification failed: {e}")
            
            await _report(100, "Scan complete")
            logger.info(f"Comprehensive scan completed for {scan_report.project_name}")
            return scan_report
            
        except Exception as e:
            logger.error(f"Comprehensive scan failed: {e}", exc_info=True)
            
            # Update scan report with error
            scan_report.status = ScanStatus.FAILED
            scan_report.completed_at = datetime.now(timezone.utc)
            scan_report.duration_seconds = elapsed_seconds(
                scan_report.started_at, scan_report.completed_at
            )
            
            scan_report.metadata["error"] = str(e)
            scan_report.metadata["error_phase"] = "comprehensive_scan"
            await scan_report.save()
            
            raise
    
    async def _analyze_repository_context(self, repository_path: str) -> Dict[str, Any]:
        """Analyze repository context for enhanced AI analysis"""
        try:
            repo_path = Path(repository_path)
            
            context = {
                "languages": [],
                "frameworks": [],
                "package_managers": [],
                "ci_cd_files": [],
                "config_files": [],
                "size_metrics": {
                    "total_files": 0,
                    "code_files": 0,
                    "total_lines": 0
                },
                "security_files": []
            }
            
            # Detect languages and frameworks
            language_patterns = {
                "python": ["*.py", "requirements.txt", "Pipfile", "pyproject.toml"],
                "javascript": ["*.js", "*.ts", "package.json", "yarn.lock"],
                "java": ["*.java", "pom.xml", "build.gradle"],
                "go": ["*.go", "go.mod", "go.sum"],
                "rust": ["*.rs", "Cargo.toml"],
                "php": ["*.php", "composer.json"],
                "ruby": ["*.rb", "Gemfile"],
                "csharp": ["*.cs", "*.csproj", "*.sln"]
            }
            
            for language, patterns in language_patterns.items():
                for pattern in patterns:
                    if list(repo_path.rglob(pattern)):
                        context["languages"].append(language)
                        break
            
            # Detect CI/CD files
            ci_patterns = [
                ".github/workflows/*.yml",
                ".github/workflows/*.yaml",
                ".gitlab-ci.yml",
                "Jenkinsfile",
                ".travis.yml",
                "azure-pipelines.yml"
            ]
            
            for pattern in ci_patterns:
                if list(repo_path.rglob(pattern)):
                    context["ci_cd_files"].append(pattern)
            
            # Detect security-related files
            security_patterns = [
                ".security.yml",
                "security.yaml",
                ".snyk",
                "dependabot.yml",
                "SECURITY.md"
            ]
            
            for pattern in security_patterns:
                if list(repo_path.rglob(pattern)):
                    context["security_files"].append(pattern)
            
            # Count files and lines
            code_extensions = {'.py', '.js', '.ts', '.java', '.go', '.rs', '.php', '.rb', '.cs', '.cpp', '.c', '.h'}
            
            for file_path in repo_path.rglob("*"):
                if file_path.is_file() and not any(part.startswith('.') for part in file_path.parts[len(repo_path.parts):]):
                    context["size_metrics"]["total_files"] += 1
                    
                    if file_path.suffix in code_extensions:
                        context["size_metrics"]["code_files"] += 1
                        try:
                            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                                context["size_metrics"]["total_lines"] += sum(1 for _ in f)
                        except Exception:
                            # Best-effort operation; a recoverable failure must not mask the primary result.
                            _ = None
            
            return context
            
        except Exception as e:
            logger.warning(f"Repository context analysis failed: {e}")
            return {"error": str(e)}
    
    async def _execute_security_scans(
        self,
        repository_path: str,
        target_url: Optional[str],
        scan_config: ScanConfig,
        scan_id: str
    ) -> List[ScanResult]:
        """Execute security scans and map orchestrator output to API results."""
        try:
            # Run comprehensive scan using advanced scanner engine
            scan_results_dict = await self.scanner_engine.scan_repository(
                repository_path,
                target_url
            )
            scan_results_dict = scan_results_dict or {}
            findings_data = [
                finding
                for finding in (scan_results_dict.get("findings") or [])
                if isinstance(finding, dict)
            ]
            raw_outcomes = scan_results_dict.get("scanner_outcomes")
            outcomes: Dict[str, Dict[str, Any]] = {}
            if isinstance(raw_outcomes, dict):
                for name, data in raw_outcomes.items():
                    if isinstance(data, dict):
                        outcomes[str(name)] = data
            scanners_used = [
                str(name) for name in (scan_results_dict.get("scanners_used") or [])
            ]
            scanner_errors = [
                str(error) for error in (scan_results_dict.get("scanner_errors") or [])
            ]

            errors_by_scanner: Dict[str, str] = {}
            for error in scanner_errors:
                prefix, separator, remainder = error.partition(":")
                key = _normalize_scanner_key(prefix if separator else "")
                if key and key not in errors_by_scanner:
                    errors_by_scanner[key] = (
                        remainder.strip() if separator else error
                    )

            ordered_names: List[str] = []
            normalized_lookup: Dict[str, str] = {}

            def _add_name(name: Any) -> None:
                text = str(name or "").strip()
                key = _normalize_scanner_key(text)
                if not text or not key or key in normalized_lookup:
                    return
                normalized_lookup[key] = text
                ordered_names.append(text)

            for name in outcomes.keys():
                _add_name(name)
            for name in scanners_used:
                _add_name(name)
            for name in (scan_results_dict.get("scanners") or {}).keys():
                _add_name(name)
            for error in scanner_errors:
                prefix, separator, _remainder = error.partition(":")
                if separator:
                    _add_name(prefix)
            for finding in findings_data:
                _add_name(finding.get("source"))

            findings_by_scanner: Dict[str, List[Dict[str, Any]]] = {}
            for finding in findings_data:
                key = _normalize_scanner_key(finding.get("source"))
                if key in normalized_lookup:
                    findings_by_scanner.setdefault(key, []).append(finding)

            normalized_used = {
                _normalize_scanner_key(name) for name in scanners_used
            }
            normalized_errors = set(errors_by_scanner.keys())
            scan_results: List[ScanResult] = []
            now = datetime.now(timezone.utc)
            for name in ordered_names:
                key = _normalize_scanner_key(name)
                outcome = outcomes.get(name)
                if outcome is None:
                    for out_name, out_data in outcomes.items():
                        if _normalize_scanner_key(out_name) == key:
                            outcome = out_data
                            break
                error = errors_by_scanner.get(key)
                if error is None and outcome is not None and outcome.get("error"):
                    error = str(outcome.get("error"))
                if error is not None:
                    error = _strip_scanner_error_prefix(error, name)

                if outcome is not None:
                    raw_status = str(outcome.get("status") or "").strip().lower()
                    if raw_status == "completed" and error is None:
                        status = ScanStatus.COMPLETED
                    else:
                        status = ScanStatus.FAILED
                    try:
                        duration = float(outcome.get("duration_seconds") or 0.0)
                    except (TypeError, ValueError):
                        duration = 0.0
                else:
                    if error is not None or key in normalized_errors:
                        status = ScanStatus.FAILED
                        if error is None:
                            error = "Scanner failed"
                    elif key in normalized_used:
                        status = ScanStatus.COMPLETED
                    else:
                        status = ScanStatus.COMPLETED
                    duration = 0.0

                scanner_type = _source_scanner(
                    name, scan_results_dict.get("scan_type") or ""
                )
                finding_objects: List[VulnerabilityFinding] = []
                if status == ScanStatus.COMPLETED:
                    for finding_dict in findings_by_scanner.get(key, []):
                        converted = self._to_vulnerability_finding(
                            finding_dict, scanner_type
                        )
                        if converted is not None:
                            finding_objects.append(converted)

                scan_results.append(
                    ScanResult(
                        scanner=scanner_type,
                        status=status,
                        started_at=now,
                        completed_at=now,
                        duration_seconds=duration,
                        findings=finding_objects,
                        error_message=(
                            error if status == ScanStatus.FAILED else None
                        ),
                        summary=_summarize_findings(finding_objects),
                    )
                )

            return scan_results

        except Exception as e:
            logger.error(f"Security scans failed: {e}")
            now = datetime.now(timezone.utc)
            return [ScanResult(
                scanner=ScannerType.SEMGREP,
                status=ScanStatus.FAILED,
                started_at=now,
                completed_at=now,
                duration_seconds=0,
                findings=[],
                summary=_default_finding_summary(),
                error_message=str(e)
            )]

    @staticmethod
    def _to_vulnerability_finding(
        finding_data: Dict[str, Any], scanner_type: ScannerType
    ) -> Optional[VulnerabilityFinding]:
        """Convert an orchestrator finding dict into a report finding."""
        if not isinstance(finding_data, dict):
            return None
        try:
            severity = SeverityLevel(
                str(finding_data.get("severity") or "medium").strip().lower()
            )
        except ValueError:
            severity = SeverityLevel.MEDIUM
        location = finding_data.get("location")
        if not isinstance(location, dict):
            location = {}
        file_path = (
            location.get("file")
            or location.get("file_path")
            or location.get("target")
            or finding_data.get("file_path")
            or ""
        )
        line_start = _first_int_value(
            location.get("line"),
            location.get("line_start"),
            location.get("line_number"),
            finding_data.get("line_number"),
        )
        line_end = _first_int_value(
            location.get("line_end"),
            location.get("end_line"),
            finding_data.get("line_end"),
        )
        column_start = _first_int_value(
            location.get("column"),
            location.get("column_start"),
            location.get("col_start"),
            location.get("col"),
            finding_data.get("column_number"),
        )
        column_end = _first_int_value(
            location.get("column_end"),
            location.get("end_column"),
            finding_data.get("column_end"),
        )
        references_raw = finding_data.get("references") or []
        references = (
            [str(item) for item in references_raw if isinstance(item, str)]
            if isinstance(references_raw, (list, tuple))
            else []
        )
        owasp_raw = finding_data.get("owasp") or []
        if isinstance(owasp_raw, str):
            owasp_category: Optional[str] = owasp_raw
        elif isinstance(owasp_raw, (list, tuple)) and owasp_raw:
            owasp_category = str(owasp_raw[0])
        else:
            owasp_category = finding_data.get("owasp_category")
        metadata: Dict[str, Any] = {}
        for key in (
            "source",
            "scan_type",
            "confidence",
            "suppressed",
            "suppression_reason",
        ):
            value = finding_data.get(key)
            if value not in (None, ""):
                metadata[key] = value
        raw_output = finding_data.get("raw_output")
        if isinstance(raw_output, dict) and raw_output:
            metadata["raw_output"] = raw_output
        rule_id = str(
            finding_data.get("rule_id") or finding_data.get("id") or ""
        )
        confidence = finding_data.get("confidence")
        return VulnerabilityFinding(
            id=str(finding_data.get("id") or rule_id or "finding"),
            scanner=scanner_type,
            rule_id=rule_id,
            title=str(finding_data.get("title") or "Security Finding"),
            description=str(finding_data.get("description") or ""),
            severity=severity,
            confidence=str(confidence) if confidence not in (None, "") else None,
            file_path=str(file_path),
            line_start=line_start,
            line_end=line_end,
            column_start=column_start,
            column_end=column_end,
            cwe_id=finding_data.get("cwe") or finding_data.get("cwe_id"),
            cve_id=finding_data.get("cve") or finding_data.get("cve_id"),
            owasp_category=owasp_category,
            references=references,
            metadata=metadata,
            remediation=(
                finding_data.get("recommendation")
                or finding_data.get("remediation")
            ),
        )
    
    async def _generate_comprehensive_ai_analysis(
        self,
        scan_results: List[ScanResult],
        repo_context: Dict[str, Any],
        scan_report: ScanReport
    ):
        """Generate comprehensive AI analysis with enhanced context"""
        try:
            # Prepare enhanced project context
            project_context = {
                "project_name": scan_report.project_name,
                "repository_url": scan_report.git_metadata.repository_url if scan_report.git_metadata else None,
                "languages": repo_context.get("languages", []),
                "frameworks": repo_context.get("frameworks", []),
                "size_metrics": repo_context.get("size_metrics", {}),
                "ci_cd_present": bool(repo_context.get("ci_cd_files", [])),
                "security_files_present": bool(repo_context.get("security_files", []))
            }
            
            # Generate AI analysis with enhanced context
            ai_analysis = await self.ai_processor.analyze_scan_results(
                scan_results,
                project_context
            )
            
            # Add additional AI-powered insights
            ai_analysis.metadata = {
                "analysis_version": "2.0",
                "context_enhanced": True,
                "repository_insights": await self._generate_repository_insights(repo_context),
                "security_maturity_score": await self._calculate_security_maturity(scan_results, repo_context)
            }
            
            return ai_analysis
            
        except Exception as e:
            logger.error(f"AI analysis failed: {e}")
            # Return minimal AI analysis on failure
            from models.report import AIAnalysis
            return AIAnalysis(
                model_used="fallback",
                executive_summary=f"AI analysis failed: {str(e)}. Basic scan completed with {sum(len(sr.findings) for sr in scan_results)} findings.",
                risk_assessment="Unable to generate AI risk assessment due to analysis failure.",
                priority_findings=[],
                recommendations=["Manual review required due to AI analysis failure."],
                secure_code_examples={},
                compliance_impact={"general": "Unable to assess compliance impact"},
                estimated_fix_time="Manual estimation required"
            )
    
    async def _process_vulnerabilities(self, scan_report: ScanReport, repo_context: Dict[str, Any]):
        """Process vulnerabilities through the vulnerability management system"""
        try:
            # Extract all findings from scan results
            all_findings = []
            for scan_result in scan_report.scan_results:
                all_findings.extend(scan_result.findings)
            
            if all_findings:
                # Process through vulnerability manager
                await self.vuln_manager.process_scan_findings(
                    scan_report.scan_id,
                    all_findings,
                    repo_context
                )
                
        except Exception as e:
            logger.warning(f"Vulnerability processing failed: {e}")
    
    async def _analyze_compliance(self, scan_report: ScanReport) -> Optional[Dict[str, Any]]:
        """Analyze compliance against security frameworks"""
        try:
            from services.compliance.compliance_analyzer import ComplianceAnalysisService
            compliance_service = ComplianceAnalysisService()
            
            # Extract findings for compliance analysis
            all_findings = []
            for scan_result in scan_report.scan_results:
                all_findings.extend(scan_result.findings)
            
            if not all_findings:
                return {"status": "clean", "frameworks_analyzed": []}
            
            # Analyze against multiple frameworks
            frameworks = ["OWASP", "NIST", "ISO27001"]
            compliance_results = {}
            
            for framework in frameworks:
                try:
                    framework_analysis = await compliance_service.analyze_framework_compliance(
                        all_findings,
                        framework
                    )
                    compliance_results[framework] = framework_analysis
                except Exception as e:
                    logger.warning(f"Compliance analysis failed for {framework}: {e}")
                    compliance_results[framework] = {"error": str(e)}
            
            return {
                "frameworks_analyzed": frameworks,
                "results": compliance_results,
                "analysis_timestamp": datetime.now(timezone.utc).isoformat()
            }
            
        except Exception as e:
            logger.warning(f"Compliance analysis failed: {e}")
            return None
    
    async def _generate_repository_insights(self, repo_context: Dict[str, Any]) -> Dict[str, Any]:
        """Generate additional repository insights"""
        insights = {
            "complexity_score": "medium",
            "security_tooling_present": bool(repo_context.get("security_files", [])),
            "ci_cd_integration": bool(repo_context.get("ci_cd_files", [])),
            "multi_language": len(repo_context.get("languages", [])) > 1,
            "estimated_risk_level": "medium"
        }
        
        # Calculate complexity based on size metrics
        size_metrics = repo_context.get("size_metrics", {})
        total_lines = size_metrics.get("total_lines", 0)
        
        if total_lines > 100000:
            insights["complexity_score"] = "high"
        elif total_lines < 1000:
            insights["complexity_score"] = "low"
        
        return insights
    
    async def _calculate_security_maturity(self, scan_results: List[ScanResult], repo_context: Dict[str, Any]) -> float:
        """Calculate security maturity score (0-10)"""
        score = 5.0  # Base score
        
        # Adjust based on findings
        total_findings = sum(len(sr.findings) for sr in scan_results)
        critical_findings = sum(
            len([f for f in sr.findings if f.severity == "critical"]) 
            for sr in scan_results
        )
        
        # Penalize for findings
        score -= min(critical_findings * 0.5, 3.0)
        score -= min((total_findings - critical_findings) * 0.1, 2.0)
        
        # Bonus for security tooling
        if repo_context.get("security_files"):
            score += 1.0
        
        # Bonus for CI/CD
        if repo_context.get("ci_cd_files"):
            score += 0.5
        
        return max(0.0, min(10.0, score))


# Global instance
enhanced_workflow = EnhancedScanningWorkflow()
