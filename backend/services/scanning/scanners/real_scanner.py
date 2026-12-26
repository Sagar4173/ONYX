"""
Real Security Scanner Implementation
Integrates actual security tools to perform genuine vulnerability scanning
"""
import asyncio
import inspect
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

from git import Repo

from onyx_cli.gate_scanner import (
    GATE_EXCLUDE_PATTERNS,
    GateScanOptions,
    run_gate_scan,
)
from onyx_cli.scanning.scanners.bandit_scanner import (
    is_bandit_policy_filtered,
    is_bandit_test_assertion,
)
from onyx_cli.scanning.scanners.safety_scanner import (
    parse_safety_output,
    severity_from_safety,
)
from onyx_cli.tool_paths import resolve_tool, unavailable_tool_path
from utils.dast_targets import normalize_dast_target_url, require_dast_authorization
from utils.repo_branches import list_remote_branches
from utils.repo_clone import GitRepoCloner, validate_repo_url
from utils.scan_scoring import (
    calculate_scanner_coverage,
    calculate_stage_coverage,
    scanner_categories,
)
from utils.scan_selection import (
    CANONICAL_SCANNER_CATEGORIES,
    DAST_SCANNER_NAMES,
    HOST_AUDIT_SCANNER_NAMES,
    ScanMode,
    has_canonical_scanner_selection,
    resolve_canonical_scanner_selection,
    resolve_repository_scan_types,
)
from utils.scrub import scrub_text

from .ai_app_scanner import AIAppScanner

logger = logging.getLogger(__name__)

# Thread pool for running blocking operations
_executor = ThreadPoolExecutor(max_workers=4)

_EXCLUDED_SCAN_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".tox",
    ".nox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
    "vendor",
    "target",
    "coverage",
    ".next",
    ".nuxt",
    ".terraform",
    "bower_components",
    "site-packages",
}

_TEST_DIR_NAMES = {
    "test",
    "tests",
    "__tests__",
    "spec",
    "specs",
    "testdata",
    "fixtures",
    "__mocks__",
    "mocks",
}

_SOURCE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".cs", ".php",
}

_SENSITIVE_PATTERNS = [
    {
        "pattern": r'(?i)(password|pwd|pass)\s*=\s*["\'][^"\']+["\']',
        "title": "Hardcoded Password",
        "severity": "high",
        "description": "Password appears to be hardcoded in source code",
    },
    {
        "pattern": r'(?i)(api[_-]?key|apikey|access[_-]?token)\s*=\s*["\'][^"\']+["\']',
        "title": "Hardcoded API Key",
        "severity": "high",
        "description": "API key appears to be hardcoded in source code",
    },
    {
        "pattern": r"eval\s*\(",
        "title": "Use of eval()",
        "severity": "medium",
        "description": "Use of eval() function can lead to code injection vulnerabilities",
    },
    {
        "pattern": r"exec\s*\(",
        "title": "Use of exec()",
        "severity": "medium",
        "description": "Use of exec() function can lead to code injection vulnerabilities",
    },
]


def _ascii_text(value: Any, limit: int = 500) -> str:
    """Scrub and ASCII-safe text for logs and finding fields."""
    scrubbed = str(value or "")
    try:
        scrubbed = scrub_text(scrubbed, limit=limit)
    except Exception:
        scrubbed = scrubbed[:limit]
    return scrubbed.encode("ascii", "replace").decode("ascii")


_SECRET_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|apikey|"
    r"access[_-]?token)\b(\s*[:=]\s*)([\"'])([^\"']{1,200})\3"
)
_MAX_CODE_CONTEXT_FILE_BYTES = 1_000_000
_MAX_CODE_CONTEXT_LINES = 25


def _scrub_code_line(line: str, limit: int = 400) -> str:
    """Redact credential-looking values while keeping code readable."""
    text = _SECRET_ASSIGNMENT_RE.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}[REDACTED]{m.group(3)}",
        line.rstrip("\r\n"),
    )
    try:
        text = scrub_text(text, limit=limit)
    except Exception:
        text = text[:limit]
    return text


class RealSecurityScanner:
    """
    Real security scanner that uses actual security tools to scan repositories
    """
    
    def __init__(self, temp_dir: Optional[str] = None):
        """
        Initialize the security scanner
        
        Args:
            temp_dir: Directory for temporary repository clones
        """
        self.temp_dir = (
            os.path.realpath(temp_dir)
            if temp_dir
            else tempfile.mkdtemp(prefix="secdev_scan_")
        )
        self.findings = []
        self.scan_metadata = {}
        self.failed_stages: List[str] = []
        self.failed_tools: set[str] = set()
        self._progress_callback = None

    async def _emit_progress(
        self,
        progress: Optional[int] = None,
        message: Optional[str] = None,
        *,
        level: str = "SCAN",
        current_scanner: Optional[str] = None,
        event: str = "info",
        stage: Optional[str] = None,
        tool: Optional[str] = None,
        findings: Optional[int] = None,
        error: Optional[str] = None,
        scanners: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        """Send a bounded progress event to the scan orchestrator, if attached."""
        callback = self._progress_callback
        if callback is None:
            return
        payload: Dict[str, Any] = {
            "event": event,
            "progress": progress,
            "level": level,
            "message": message,
            "current_scanner": current_scanner or message,
            "stage": stage,
            "tool": tool,
        }
        if findings is not None:
            payload["findings"] = findings
        if error is not None:
            payload["error"] = error
        if scanners is not None:
            payload["scanners"] = scanners
        try:
            result = callback(payload)
            if inspect.isawaitable(result):
                await result
        except Exception as exc:
            logger.debug(
                "Scan progress callback failed: %s",
                _ascii_text(str(exc) or type(exc).__name__),
            )

    @staticmethod
    def _attach_code_context(findings: List[Dict[str, Any]], repo_path: str) -> None:
        """Attach a small, secret-scrubbed code excerpt to findings before cleanup."""
        if not findings or not repo_path:
            return
        root = Path(repo_path).resolve()
        cache: Dict[str, Optional[List[str]]] = {}

        def read_lines(candidate: Path) -> Optional[List[str]]:
            key = str(candidate)
            if key in cache:
                return cache[key]
            lines: Optional[List[str]] = None
            try:
                if (
                    candidate.is_file()
                    and candidate.stat().st_size <= _MAX_CODE_CONTEXT_FILE_BYTES
                ):
                    text = candidate.read_text(encoding="utf-8", errors="ignore")
                    if "\x00" not in text[:4096]:
                        lines = text.splitlines()
            except OSError:
                lines = None
            cache[key] = lines
            return lines

        for finding in findings:
            if not isinstance(finding, dict) or finding.get("code_context"):
                continue
            file_path = str(finding.get("file_path") or "").strip()
            if not file_path:
                continue
            try:
                raw = Path(file_path)
                candidate = (raw if raw.is_absolute() else root / raw).resolve()
                if not candidate.is_relative_to(root):
                    continue
                lines = read_lines(candidate)
                if not lines:
                    continue
                try:
                    line_number = max(1, int(finding.get("line_number") or 1))
                except (TypeError, ValueError):
                    line_number = 1
                line_number = min(line_number, len(lines))
                start = max(1, line_number - 5)
                end = min(len(lines), line_number + 10, start + _MAX_CODE_CONTEXT_LINES - 1)
                finding["code_context"] = {
                    "start_line": start,
                    "end_line": end,
                    "language": candidate.suffix.lower().lstrip(".") or "text",
                    "lines": [
                        {
                            "number": number,
                            "text": _scrub_code_line(lines[number - 1]),
                        }
                        for number in range(start, end + 1)
                    ],
                }
            except (OSError, ValueError):
                continue
    
    @staticmethod
    def _zap_tool_path() -> str:
        for name in ("zap.sh", "zap", "zap.bat", "zap.exe"):
            found = resolve_tool(name)
            if found:
                return found
        return unavailable_tool_path("zap")

    @staticmethod
    def _canonical_scanner_config(
        dast_target_url: Optional[str] = None,
        host_audit_enabled: bool = False,
    ):
        from onyx_cli.scanning.base.config import ScanConfig

        def tool(name: str) -> str:
            return resolve_tool(name) or unavailable_tool_path(name)

        return ScanConfig(
            scan_timeout=600,
            semgrep_timeout=600,
            sast_exclude_patterns=list(GATE_EXCLUDE_PATTERNS),
            bandit_path=tool("bandit"),
            semgrep_path=tool("semgrep"),
            gitleaks_path=tool("gitleaks"),
            trivy_path=tool("trivy"),
            checkov_path=tool("checkov"),
            codeql_path=tool("codeql"),
            safety_path=tool("safety"),
            sops_path=tool("sops"),
            nuclei_path=tool("nuclei"),
            lynis_path=tool("lynis"),
            zap_path=RealSecurityScanner._zap_tool_path(),
            dast_target_allowlist=[dast_target_url] if dast_target_url else [],
            lynis_host_audit=bool(host_audit_enabled),
            iac_frameworks=["terraform", "cloudformation", "kubernetes", "dockerfile"],
        )

    def _build_canonical_scanner_map(
        self,
        selected_names: List[str],
        dast_target_url: Optional[str] = None,
        host_audit_enabled: bool = False,
    ):
        from onyx_cli.scanning.scanners import (
            AIAppScanner,
            BanditScanner,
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

        classes = {
            "ai-app": AIAppScanner,
            "bandit": BanditScanner,
            "checkov": CheckovScanner,
            "codeql": CodeQLScanner,
            "dependency-governance": DependencyGovernanceScanner,
            "detect-secrets": DetectSecretsScanner,
            "gitleaks": GitLeaksScanner,
            "lynis": LynisScanner,
            "nuclei": NucleiScanner,
            "safety": SafetyScanner,
            "semgrep": SemgrepScanner,
            "sops": SopsScanner,
            "trivy": TrivyScanner,
            "zap": ZAPScanner,
        }
        config = self._canonical_scanner_config(
            dast_target_url=dast_target_url,
            host_audit_enabled=host_audit_enabled,
        )
        return {
            name: classes[name](config)
            for name in selected_names
            if name in classes
        }

    def _wrapper_finding_to_detail(
        self, finding: Any, repo_path: str
    ) -> Dict[str, Any]:
        raw = {}
        try:
            raw = finding.to_dict().get("raw_output") or {}
        except Exception:
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        location = getattr(finding, "location", None) or {}
        if not isinstance(location, dict):
            location = {}
        raw_file = (
            location.get("file")
            or location.get("file_path")
            or location.get("target")
            or ""
        )
        file_path = ""
        if raw_file:
            raw_file_text = str(raw_file)
            if os.path.isabs(raw_file_text):
                file_path = self._get_relative_path(raw_file_text, repo_path)
            else:
                file_path = raw_file_text.replace("\\", "/")
                while file_path.startswith("./"):
                    file_path = file_path[2:]
                file_path = file_path.lstrip("/")

        def first_int(*keys):
            for key in keys:
                value = location.get(key)
                if value in (None, ""):
                    continue
                try:
                    return int(value)
                except (TypeError, ValueError):
                    continue
            return 0

        severity = getattr(finding, "severity", "medium")
        severity = str(getattr(severity, "value", severity)).lower()
        owasp = getattr(finding, "owasp", None)
        if isinstance(owasp, (list, tuple)):
            owasp_text = ", ".join(str(item) for item in owasp) or "Security"
        else:
            owasp_text = str(owasp or "Security")
        evidence_text = raw.get("evidence") or raw.get("code") or raw.get("snippet") or ""
        result = {
            "title": getattr(finding, "title", "") or getattr(finding, "rule_id", "Finding"),
            "severity": severity if severity in ("critical", "high", "medium", "low", "info") else "medium",
            "scanner": str(getattr(finding, "source", "") or "unknown"),
            "description": str(getattr(finding, "description", "") or ""),
            "file_path": file_path,
            "line_number": first_int("line", "line_start", "line_number", "start_line"),
            "column_number": first_int("column", "col_start", "column_number"),
            "rule_id": str(getattr(finding, "rule_id", "") or "UNKNOWN"),
            "cwe_id": getattr(finding, "cwe", None),
            "cve_id": getattr(finding, "cve", None),
            "confidence": str(getattr(finding, "confidence", "") or "MEDIUM").upper(),
            "code_snippet": scrub_text(str(evidence_text), limit=200),
            "owasp_category": owasp_text,
            "recommendation": getattr(finding, "recommendation", None) or "",
        }
        for key in (
            "package_name",
            "vulnerable_spec",
            "hashed_secret",
            "secret_type",
            "is_secret",
            "is_verified",
        ):
            if raw.get(key) not in (None, ""):
                result[key] = raw[key]
        return result

    async def _run_canonical_scanners(
        self,
        repo_path: str,
        selected_names: List[str],
        requested_scan_types: List[str],
        unsupported_scan_types: List[str],
        dast_target_url: Optional[str] = None,
        host_audit_enabled: bool = False,
        dast_authorized: bool = False,
    ) -> Dict[str, Any]:
        dast_selected = [
            name for name in selected_names if name in DAST_SCANNER_NAMES
        ]
        target_url = (
            normalize_dast_target_url(dast_target_url)
            if dast_target_url
            else None
        )
        if dast_selected:
            if not target_url:
                raise ValueError(
                    "DAST scanners (Nuclei, ZAP) require a target URL."
                )
            require_dast_authorization(dast_authorized)
        if any(name in HOST_AUDIT_SCANNER_NAMES for name in selected_names):
            if not host_audit_enabled:
                raise ValueError(
                    "Lynis requires explicit host audit opt-in."
                )
        scanner_map = self._build_canonical_scanner_map(
            selected_names,
            dast_target_url=target_url,
            host_audit_enabled=host_audit_enabled,
        )
        if not scanner_map:
            raise ValueError(
                "No project-compatible scanners were selected"
            )

        async def forward_gate_progress(event: Dict[str, Any]) -> None:
            if not isinstance(event, dict):
                return
            await self._emit_progress(
                event.get("progress"),
                event.get("message"),
                level=str(event.get("level") or "SCAN"),
                current_scanner=event.get("current_scanner")
                or event.get("message"),
                event=str(event.get("event") or "info"),
                stage=event.get("stage"),
                tool=event.get("tool"),
                findings=event.get("findings"),
                error=event.get("error"),
                scanners=event.get("scanners"),
            )

        scanner_targets = (
            {name: target_url for name in dast_selected if target_url}
            if target_url
            else None
        )
        outcome = await run_gate_scan(
            repo_path,
            scanners=scanner_map,
            options=GateScanOptions(timeout_seconds=600),
            scanner_targets=scanner_targets,
            progress_callback=forward_gate_progress,
        )
        findings = [
            self._wrapper_finding_to_detail(finding, repo_path)
            for finding in outcome.findings
        ]
        self._attach_code_context(findings, repo_path)
        findings_by_severity = self._categorize_findings(findings)
        repo_metadata = await self._get_repo_metadata(repo_path)

        tools_used = list(dict.fromkeys(outcome.scanners_used))
        failed_tools: List[str] = []
        for name in outcome.scanners_skipped:
            if name not in failed_tools:
                failed_tools.append(name)
        for error in outcome.scanner_errors:
            name = str(error).split(":", 1)[0].strip()
            if name in scanner_map and name not in failed_tools:
                failed_tools.append(name)
        if not tools_used and not failed_tools:
            failed_tools = list(scanner_map.keys())
        failed_stages = sorted(
            {
                CANONICAL_SCANNER_CATEGORIES[name]
                for name in failed_tools
                if name in CANONICAL_SCANNER_CATEGORIES
            }
        )
        self.failed_tools = set(failed_tools)
        self.failed_stages = list(failed_stages)
        stage_coverage = calculate_scanner_coverage(
            selected_names, tools_used, failed_tools
        )
        categories = scanner_categories(selected_names)

        await self._emit_progress(
            78,
            f"Completed {len(tools_used)} of {len(scanner_map)} scanner(s): "
            f"{len(findings)} finding(s)",
            current_scanner="Preparing results",
            event="scan_finalizing",
        )
        return {
            "total_findings": len(findings),
            "findings_by_severity": findings_by_severity,
            "detailed_findings": findings,
            "repository_metadata": repo_metadata,
            "scan_metadata": {
                "scan_types": categories,
                "requested_scan_types": requested_scan_types,
                "unsupported_scan_types": unsupported_scan_types,
                "selected_scanners": selected_names,
                "failed_stages": failed_stages,
                "failed_tools": failed_tools,
                "tools_used": tools_used,
                "stage_coverage": stage_coverage,
                "scanned_files": self._count_files(repo_path),
                "scan_completed": True,
            },
        }

    async def scan_live(
        self,
        target_url: str,
        scan_types: Optional[List[str]] = None,
        dast_authorized: bool = False,
        progress_callback=None,
    ) -> Dict[str, Any]:
        """Run an authorized Live Application Scan without cloning a repo."""
        require_dast_authorization(dast_authorized)
        normalized = normalize_dast_target_url(target_url)
        requested_types = list(scan_types or list(DAST_SCANNER_NAMES))
        selected_canonical, unsupported = resolve_canonical_scanner_selection(
            requested_types
        )
        if (
            unsupported
            or not selected_canonical
            or any(
                name not in DAST_SCANNER_NAMES
                for name in selected_canonical
            )
        ):
            raise ValueError(
                "Live Application Scan supports only DAST scanners "
                "(Nuclei, ZAP)."
            )
        self._progress_callback = progress_callback
        self.failed_stages = []
        self.failed_tools = set()
        live_root = tempfile.mkdtemp(prefix="onyx_live_")
        try:
            await self._emit_progress(
                18,
                "Authorized live target verified; preparing DAST scanners",
                current_scanner="Live target ready",
                event="target_verified",
            )
            result = await self._run_canonical_scanners(
                live_root,
                selected_canonical,
                requested_types,
                [],
                dast_target_url=normalized,
                host_audit_enabled=False,
                dast_authorized=True,
            )
            result["repository_metadata"] = {}
            result["scan_metadata"]["scan_mode"] = ScanMode.LIVE.value
            result["scan_metadata"]["scan_target_url"] = normalized
            result["scan_metadata"]["scanned_files"] = {}
            return result
        finally:
            self._progress_callback = None
            await self._cleanup(live_root)

    async def scan_repository(
        self,
        repository_url: str,
        branch: str = "main",
        scan_types: Optional[List[str]] = None,
        access_token: Optional[str] = None,
        progress_callback=None,
        dast_target_url: Optional[str] = None,
        host_audit_enabled: bool = False,
        dast_authorized: bool = False,
    ) -> Dict[str, Any]:
        """
        Perform comprehensive security scan of a repository
        
        Args:
            repository_url: GitHub repository URL
            branch: Branch to scan
            scan_types: Requested categories (sast, secrets, sca/dependency).
                When omitted, every implemented repository stage runs.
            access_token: Optional read credential used only for clone and
                default-branch lookup; never written to results or logs.
            progress_callback: Optional callable/async callable receiving
                bounded progress events while the scan runs.
            
        Returns:
            Dictionary containing scan results and findings
        """
        logger.info(
            "Starting real security scan of %s",
            scrub_text(repository_url, limit=500),
        )

        canonical_selection = has_canonical_scanner_selection(scan_types)
        selected_canonical: List[str] = []
        requested_types, selected_types, unsupported_types = (
            resolve_repository_scan_types(scan_types)
        )
        if canonical_selection:
            selected_canonical, canonical_unsupported = (
                resolve_canonical_scanner_selection(scan_types)
            )
            unsupported_types = list(
                dict.fromkeys([*unsupported_types, *canonical_unsupported])
            )
            if not selected_canonical:
                requested_label = ", ".join(unsupported_types or requested_types)
                raise ValueError(
                    "Requested scanners are not supported for project scans: "
                    f"{requested_label}"
                )
        elif not selected_types:
            requested_label = ", ".join(unsupported_types or requested_types)
            raise ValueError(
                "Requested scan types are not supported by the repository "
                f"scanner: {requested_label}"
            )

        self._progress_callback = progress_callback
        repo_path = None
        try:
            # Clone repository
            self.failed_stages = []
            self.failed_tools = set()
            await self._emit_progress(
                10,
                "Cloning repository and checking out branch...",
                current_scanner="Cloning repository",
                event="clone_started",
            )
            repo_path = await self._clone_repository(
                repository_url, branch, access_token
            )
            await self._emit_progress(
                18,
                "Repository cloned; preparing scanner workspace",
                current_scanner="Repository ready",
                event="clone_completed",
            )

            if canonical_selection:
                result = await self._run_canonical_scanners(
                    repo_path,
                    selected_canonical,
                    requested_types or list(scan_types or []),
                    unsupported_types,
                    dast_target_url=dast_target_url,
                    host_audit_enabled=host_audit_enabled,
                    dast_authorized=dast_authorized,
                )
                logger.info(
                    "Scan completed: %d findings found",
                    result["total_findings"],
                )
                return result

            tool_specs = {
                "sast": (
                    ("bandit", "SAST analysis (Bandit)", self._run_sast_scan),
                    ("custom", "Code quality checks", self._run_code_quality_scan),
                    ("ai-app", "AI application scan", self._run_ai_app_scan),
                ),
                "secrets": (
                    ("detect-secrets", "Secrets detection (detect-secrets)", self._run_secrets_scan),
                ),
                "dependency": (
                    ("safety", "Dependency scan (Safety)", self._run_dependency_scan),
                ),
            }
            tool_steps = []
            for stage in ("sast", "secrets", "dependency"):
                if stage in selected_types:
                    for tool, label, runner in tool_specs[stage]:
                        tool_steps.append((stage, tool, label, runner))

            findings = []
            step_span = 54.0 / max(len(tool_steps), 1)
            for index, (stage, tool, label, runner) in enumerate(tool_steps):
                step_start = int(round(20 + index * step_span))
                step_end = int(round(20 + (index + 1) * step_span))
                already_failed = tool in self.failed_tools
                await self._emit_progress(
                    step_start,
                    f"Running {label}...",
                    current_scanner=label,
                    event="tool_started",
                    stage=stage,
                    tool=tool,
                )
                try:
                    tool_findings = await runner(repo_path)
                except Exception as exc:
                    logger.warning(
                        "%s crashed: %s",
                        label,
                        _ascii_text(str(exc) or type(exc).__name__),
                    )
                    self._mark_stage_failed(stage)
                    self._mark_tool_failed(tool)
                    tool_findings = []
                findings.extend(tool_findings)
                if not already_failed and tool in self.failed_tools:
                    await self._emit_progress(
                        step_end,
                        f"{label} failed; continuing with remaining scanners",
                        level="WARN",
                        current_scanner=f"{label} failed",
                        event="tool_failed",
                        stage=stage,
                        tool=tool,
                    )
                else:
                    await self._emit_progress(
                        step_end,
                        f"{label} completed: {len(tool_findings)} finding(s)",
                        current_scanner=f"{label} completed",
                        event="tool_completed",
                        stage=stage,
                        tool=tool,
                    )
            
            self._attach_code_context(findings, repo_path)

            # Categorize findings by severity
            findings_by_severity = self._categorize_findings(findings)
            
            # Get repository metadata
            repo_metadata = await self._get_repo_metadata(repo_path)

            expected_tools = []
            if "sast" in selected_types:
                expected_tools.extend(["bandit", "custom", "ai-app"])
            if "secrets" in selected_types:
                expected_tools.append("detect-secrets")
            if "dependency" in selected_types:
                expected_tools.append("safety")
            tools_used = [
                tool for tool in expected_tools if tool not in self.failed_tools
            ]
            stage_coverage = calculate_stage_coverage(
                selected_types, tools_used, sorted(self.failed_tools)
            )

            await self._emit_progress(
                78,
                "All requested scanners finished; preparing results",
                current_scanner="Preparing results",
                event="scan_finalizing",
            )
            
            result = {
                'total_findings': len(findings),
                'findings_by_severity': findings_by_severity,
                'detailed_findings': findings,
                'repository_metadata': repo_metadata,
                'scan_metadata': {
                    'scan_types': selected_types,
                    'requested_scan_types': requested_types or selected_types,
                    'unsupported_scan_types': unsupported_types,
                    'failed_stages': list(self.failed_stages),
                    'failed_tools': sorted(self.failed_tools),
                    'tools_used': tools_used,
                    'stage_coverage': stage_coverage,
                    'scanned_files': self._count_files(repo_path),
                    'scan_completed': True
                }
            }
            
            logger.info("Scan completed: %d findings found", len(findings))
            return result
            
        except Exception as e:
            logger.error("Scan failed: %s", scrub_text(str(e), limit=500))
            raise
        finally:
            self._progress_callback = None
            # Cleanup
            await self._cleanup(repo_path)
    
    @staticmethod
    def _is_missing_branch_error(error: Exception) -> bool:
        """Return True when clone failed because the requested branch is absent."""
        message = str(error).lower()
        return (
            "could not find remote ref" in message
            or ("remote branch" in message and "not found" in message)
        )

    def _clone_repository_sync(
        self,
        repository_url: str,
        branch: str,
        clone_path: str,
        access_token: Optional[str] = None,
    ) -> str:
        """Synchronous clone operation to run in thread pool"""
        try:
            clone_env = GitRepoCloner._clone_environment(
                repository_url, access_token, follow_redirects=False
            )
            logger.info("Cloning repository to %s", clone_path)
            Repo.clone_from(
                repository_url,
                clone_path,
                branch=branch,
                depth=1,
                env=clone_env,
            )
            logger.info("Repository cloned successfully")
            return clone_path
        except Exception as e:
            if self._is_missing_branch_error(e):
                try:
                    detected = list_remote_branches(
                        repository_url, access_token
                    )
                except Exception as lookup_error:
                    logger.warning(
                        "Could not detect default branch after clone failure: %s",
                        scrub_text(str(lookup_error), limit=300),
                    )
                else:
                    default_branch = detected.get("default_branch")
                    if default_branch and default_branch != branch:
                        logger.warning(
                            "Configured branch %s not found; retrying with default branch %s",
                            scrub_text(branch, limit=100),
                            scrub_text(default_branch, limit=100),
                        )
                        shutil.rmtree(clone_path, ignore_errors=True)
                        os.makedirs(clone_path, exist_ok=True)
                        try:
                            Repo.clone_from(
                                repository_url,
                                clone_path,
                                branch=default_branch,
                                depth=1,
                                env=clone_env,
                            )
                            logger.info(
                                "Repository cloned successfully using default branch"
                            )
                            return clone_path
                        except Exception as retry_error:
                            logger.error(
                                "Failed to clone repository using default branch: %s",
                                scrub_text(str(retry_error), limit=500),
                            )
                            raise
            logger.error(
                "Failed to clone repository: %s", scrub_text(str(e), limit=500)
            )
            raise
    
    async def _clone_repository(
        self,
        repository_url: str,
        branch: str,
        access_token: Optional[str] = None,
    ) -> str:
        """Clone repository to temporary directory (non-blocking)"""
        validate_repo_url(repository_url)
        # Use a constant prefix. The repository name comes from user input,
        # and deriving a temp-directory name from it makes all later uses of
        # the clone path look like path injection.
        clone_path = tempfile.mkdtemp(prefix="onyx_repo_", dir=self.temp_dir)
        
        # Run blocking git clone in thread pool to avoid blocking event loop
        loop = asyncio.get_event_loop()
        try:
            return await loop.run_in_executor(
                _executor,
                self._clone_repository_sync,
                repository_url,
                branch,
                clone_path,
                access_token,
            )
        except Exception:
            await self._cleanup(clone_path)
            raise
    
    async def _run_ai_app_scan(self, repo_path: str) -> List[Dict[str, Any]]:
        """Run the deterministic OWASP LLM/MCP scanner on the clone."""
        try:
            scanner = AIAppScanner()
            results = await scanner.scan(repo_path, "real-scan-ai-app")
        except Exception as exc:
            logger.error(
                "AI app scan error: %s",
                _ascii_text(str(exc) or type(exc).__name__),
            )
            self._mark_stage_failed("sast")
            self._mark_tool_failed("ai-app")
            return []

        findings = []
        for finding in results:
            location = finding.location or {}
            raw = finding.raw_output or {}
            severity = getattr(finding.severity, "value", finding.severity)
            findings.append(
                {
                    "title": finding.title,
                    "severity": str(severity),
                    "scanner": "ai-app",
                    "description": finding.description,
                    "file_path": location.get("file", ""),
                    "line_number": location.get("line", 0),
                    "column_number": location.get("column", 1),
                    "rule_id": finding.rule_id,
                    "cwe_id": finding.cwe,
                    "confidence": finding.confidence,
                    "code_snippet": scrub_text(str(raw.get("evidence", "")), limit=200),
                    "owasp_category": raw.get("owasp", "LLM"),
                    "recommendation": finding.recommendation or "",
                }
            )
        logger.info("AI app scanner found %s issues", len(findings))
        return findings

    async def _run_sast_scan(self, repo_path: str) -> List[Dict[str, Any]]:
        """Run Static Application Security Testing using Bandit (Python)"""
        findings = []
        ini_path: Optional[Path] = None
        
        try:
            # Check if there are Python files to scan
            root = Path(repo_path)
            python_files = []
            if root.is_dir():
                for current_root, dirs, files in os.walk(root):
                    dirs[:] = sorted(
                        d for d in dirs if d.lower() not in _EXCLUDED_SCAN_DIRS
                    )
                    for name in files:
                        if name.lower().endswith(".py"):
                            python_files.append(Path(current_root) / name)
            if not python_files:
                logger.info("No Python files found for SAST scan")
                return findings
            
            logger.info("Found %d Python files to scan", len(python_files))
            
            # Check if Bandit is installed
            try:
                bandit_check = await asyncio.to_thread(
                    subprocess.run,
                    ['bandit', '--version'],
                    capture_output=True,
                    text=True
                )
            except FileNotFoundError:
                logger.warning("Bandit command not found. Install with: pip install bandit")
                self._mark_stage_failed("sast")
                self._mark_tool_failed("bandit")
                return findings
            except Exception as exc:
                logger.warning("Bandit availability check failed: %s", _ascii_text(str(exc)))
                self._mark_stage_failed("sast")
                self._mark_tool_failed("bandit")
                return findings
            
            if bandit_check.returncode != 0:
                logger.warning("Bandit not installed. Install with: pip install bandit")
                self._mark_stage_failed("sast")
                self._mark_tool_failed("bandit")
                return findings
            
            # Run Bandit scan (in thread to avoid blocking event loop).
            # Bandit auto-discovers repository `.bandit` files, so pass a
            # trusted empty INI outside the repository and avoid running from
            # the repository working directory.
            fd, ini_name = tempfile.mkstemp(
                prefix="onyx-bandit-", suffix=".ini"
            )
            ini_path = Path(ini_name)
            try:
                os.close(fd)
            except OSError:
                # Malformed or unavailable input; ignore this recoverable error and continue.
                pass
            ini_path.write_text("[bandit]\n", encoding="utf-8")
            bandit_cmd = [
                'bandit', '-r', repo_path, '-f', 'json', '--quiet',
                '--ini', str(ini_path),
            ]
            
            try:
                result = await asyncio.to_thread(
                    subprocess.run,
                    bandit_cmd,
                    capture_output=True,
                    text=True,
                )
            except FileNotFoundError:
                logger.warning("Bandit command not found. Install with: pip install bandit")
                self._mark_stage_failed("sast")
                self._mark_tool_failed("bandit")
                return findings
            except Exception as exc:
                logger.error("SAST scan error: %s", _ascii_text(str(exc)))
                self._mark_stage_failed("sast")
                self._mark_tool_failed("bandit")
                return findings

            if not result.stdout:
                if result.returncode not in (0, 1):
                    logger.warning(
                        "Bandit scan failed (exit %s): %s",
                        result.returncode,
                        _ascii_text(getattr(result, "stderr", "")),
                    )
                    self._mark_stage_failed("sast")
                    self._mark_tool_failed("bandit")
                return findings

            try:
                bandit_data = json.loads(result.stdout)
            except json.JSONDecodeError as e:
                logger.warning("Failed to parse Bandit output: %s", _ascii_text(str(e)))
                self._mark_stage_failed("sast")
                self._mark_tool_failed("bandit")
                return findings

            if not isinstance(bandit_data, dict):
                logger.warning("Unexpected Bandit output structure")
                self._mark_stage_failed("sast")
                self._mark_tool_failed("bandit")
                return findings

            filtered_test_assertions = 0
            filtered_policy = 0
            for issue in bandit_data.get('results', []) or []:
                if not isinstance(issue, dict):
                    continue
                relative_path = self._get_relative_path(
                    issue.get('filename', ''), repo_path
                )
                rule_id = issue.get('test_id', 'UNKNOWN')
                if is_bandit_test_assertion(rule_id, relative_path):
                    filtered_test_assertions += 1
                    continue
                if is_bandit_policy_filtered(issue, relative_path):
                    filtered_policy += 1
                    continue
                finding = {
                    'title': issue.get('test_name', 'Unknown Security Issue'),
                    'severity': self._map_bandit_severity(issue.get('issue_severity', 'LOW')),
                    'scanner': 'Bandit-SAST',
                    'description': issue.get('issue_text', 'Security issue detected'),
                    'file_path': relative_path,
                    'line_number': issue.get('line_number', 0),
                    'rule_id': rule_id,
                    'cwe_id': issue.get('more_info', '').split('/')[-1] if issue.get('more_info') else None,
                    'confidence': issue.get('issue_confidence', 'UNDEFINED'),
                    'code_snippet': scrub_text(str(issue.get('code', '')).strip(), limit=200),
                    'owasp_category': self._get_owasp_category(rule_id)
                }
                findings.append(finding)

            if filtered_test_assertions:
                logger.info(
                    "Filtered %d Bandit B101 test assertion finding(s)",
                    filtered_test_assertions,
                )
            if filtered_policy:
                logger.info(
                    "Filtered %d reviewed Bandit policy finding(s)",
                    filtered_policy,
                )
                
            logger.info("Bandit found %d security issues", len(findings))
            
        except Exception as e:
            logger.error("SAST scan error: %s", _ascii_text(str(e)))
            self._mark_stage_failed("sast")
            self._mark_tool_failed("bandit")
        finally:
            if ini_path is not None:
                try:
                    ini_path.unlink(missing_ok=True)
                except OSError:
                    # Malformed or unavailable input; ignore this recoverable error and continue.
                    pass
        
        return findings
    
    def _mark_stage_failed(self, stage: str) -> None:
        if stage not in self.failed_stages:
            self.failed_stages.append(stage)

    def _mark_tool_failed(self, tool: str) -> None:
        failed_tools = getattr(self, "failed_tools", None)
        if failed_tools is None:
            failed_tools = set()
            self.failed_tools = failed_tools
        failed_tools.add(tool)

    async def _run_secrets_scan(self, repo_path: str) -> List[Dict[str, Any]]:
        """Run secrets detection using detect-secrets"""
        findings = []
        
        try:
            # Check if detect-secrets is installed
            secrets_check = await asyncio.to_thread(
                subprocess.run,
                ['detect-secrets', '--version'],
                capture_output=True,
                text=True
            )
            
            if secrets_check.returncode != 0:
                logger.warning("detect-secrets not installed. Install with: pip install detect-secrets")
                self._mark_stage_failed("secrets")
                self._mark_tool_failed("detect-secrets")
                return findings
            
            # Run detect-secrets scan (in thread to avoid blocking event loop).
            # `detect-secrets scan` only reads settings from an explicit
            # `--baseline`; repository `.secrets.baseline` files are not
            # loaded implicitly. Keep the trusted working directory so no
            # repository-relative config can influence argument or plugin
            # resolution.
            secrets_cmd = [
                'detect-secrets', 'scan', '--all-files', '--force-use-all-plugins', repo_path
            ]
            
            result = await asyncio.to_thread(
                subprocess.run,
                secrets_cmd,
                capture_output=True,
                text=True,
            )

            if result.returncode != 0:
                logger.warning(
                    "detect-secrets scan exited with status %s",
                    result.returncode,
                )
                if not result.stdout:
                    self._mark_stage_failed("secrets")
                    self._mark_tool_failed("detect-secrets")
                    return findings

            if not result.stdout:
                logger.warning("detect-secrets scan produced no output")
                self._mark_stage_failed("secrets")
                self._mark_tool_failed("detect-secrets")
                return findings

            try:
                secrets_data = json.loads(result.stdout)
            except json.JSONDecodeError as e:
                logger.warning("Failed to parse secrets scan output: %s", _ascii_text(str(e)))
                self._mark_stage_failed("secrets")
                self._mark_tool_failed("detect-secrets")
                return findings

            for file_path, secrets in secrets_data.get('results', {}).items():
                for secret in secrets:
                    finding = {
                        'title': f"Secret Detected: {secret.get('type', 'Unknown')}",
                        'severity': 'high',  # Secrets are generally high severity
                        'scanner': 'detect-secrets',
                        'description': f"Potential {secret.get('type', 'secret')} detected in source code",
                        'file_path': self._get_relative_path(file_path, repo_path),
                        'line_number': secret.get('line_number', 0),
                        'rule_id': f"SECRET_{secret.get('type', 'UNKNOWN').upper()}",
                        'confidence': 'HIGH',
                        'owasp_category': 'A02:2021 - Cryptographic Failures',
                        # Stable per-secret identity and readable type. The
                        # hash is produced by detect-secrets; the raw value
                        # never leaves the scanner.
                        'secret_type': secret.get('type', 'Unknown'),
                        'hashed_secret': secret.get('hashed_secret', ''),
                        'is_secret': secret.get('is_secret'),
                        'is_verified': secret.get('is_verified'),
                    }
                    findings.append(finding)
                        
            logger.info("Secrets scan found %d potential secrets", len(findings))
            
        except subprocess.CalledProcessError as e:
            logger.warning("Secrets scan failed: %s", _ascii_text(str(e)))
            self._mark_stage_failed("secrets")
            self._mark_tool_failed("detect-secrets")
        except json.JSONDecodeError as e:
            logger.warning("Failed to parse secrets scan output: %s", _ascii_text(str(e)))
            self._mark_stage_failed("secrets")
            self._mark_tool_failed("detect-secrets")
        except FileNotFoundError:
            logger.warning("detect-secrets command not found. Install with: pip install detect-secrets")
            self._mark_stage_failed("secrets")
            self._mark_tool_failed("detect-secrets")
        except Exception as e:
            logger.error("Secrets scan error: %s", _ascii_text(str(e)))
            self._mark_stage_failed("secrets")
            self._mark_tool_failed("detect-secrets")
        
        return findings
    
    def _find_python_dependency_files(self, repo_path: str) -> List[Path]:
        root = Path(repo_path)
        if not root.is_dir():
            return []
        found: List[Path] = []
        for current_root, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d.lower() not in _EXCLUDED_SCAN_DIRS)
            for name in sorted(files):
                lowered = name.lower()
                if (
                    lowered in {"pipfile", "pyproject.toml", "setup.py", "setup.cfg"}
                    or (lowered.startswith("requirements") and lowered.endswith(".txt"))
                    or (
                        lowered.endswith("-requirements.txt")
                        and lowered != "-requirements.txt"
                    )
                ):
                    found.append(Path(current_root) / name)
        return found

    def _safety_entry_to_finding(
        self, entry: Dict[str, Any], repo_path: str
    ) -> Dict[str, Any]:
        package = str(entry.get("package_name") or "Unknown")
        file_value = str(entry.get("file") or "")
        file_path = (
            self._get_relative_path(file_value, repo_path)
            if file_value
            else "requirements.txt"
        )
        try:
            severity = str(severity_from_safety(entry).value)
        except Exception:
            severity = "high"
        advisory = str(
            entry.get("advisory")
            or entry.get("description")
            or "Vulnerable dependency detected"
        )
        entry_id = str(entry.get("id") or "UNKNOWN")
        return {
            "title": f"Vulnerable Dependency: {package}",
            "severity": severity,
            "scanner": "Safety-SCA",
            "description": scrub_text(advisory, limit=500),
            "file_path": file_path,
            "line_number": 1,
            "rule_id": f"VULN_DEP_{entry_id}",
            "cve_id": entry.get("cve"),
            "package_name": package,
            "vulnerable_spec": entry.get("vulnerable_spec", ""),
            "owasp_category": "A06:2021 - Vulnerable and Outdated Components",
        }

    def _mark_dependency_failed(self) -> None:
        self._mark_stage_failed("dependency")
        self._mark_tool_failed("safety")

    async def _run_dependency_scan(self, repo_path: str) -> List[Dict[str, Any]]:
        """Run dependency vulnerability scan using Safety (Python)"""
        findings: List[Dict[str, Any]] = []

        try:
            dep_paths = self._find_python_dependency_files(repo_path)
            if not dep_paths:
                logger.info("No Python dependency files found for vulnerability scan")
                return findings

            logger.info("Found %d dependency files", len(dep_paths))

            try:
                safety_check = await asyncio.to_thread(
                    subprocess.run,
                    ['safety', '--version'],
                    capture_output=True,
                    text=True
                )
            except FileNotFoundError:
                logger.warning("Safety command not found. Install with: pip install safety")
                self._mark_dependency_failed()
                return findings
            except Exception as exc:
                logger.warning(
                    "Safety availability check failed: %s",
                    _ascii_text(str(exc)),
                )
                self._mark_dependency_failed()
                return findings

            if safety_check.returncode != 0:
                logger.warning("Safety not installed. Install with: pip install safety")
                self._mark_dependency_failed()
                return findings

            version_text = (
                f"{getattr(safety_check, 'stdout', '') or ''}\n"
                f"{getattr(safety_check, 'stderr', '') or ''}"
            )
            match = re.search(r"(\d+)\.(\d+)", version_text)
            major = int(match.group(1)) if match else 3

            if major >= 3:
                safety_cmd = [
                    'safety', '--disable-optional-telemetry',
                    'scan', '--target', repo_path, '--output', 'json',
                ]
                try:
                    result = await asyncio.to_thread(
                        subprocess.run,
                        safety_cmd,
                        capture_output=True,
                        text=True,
                        cwd=repo_path,
                    )
                except FileNotFoundError:
                    logger.warning(
                        "Safety command not found. Install with: pip install safety"
                    )
                    self._mark_dependency_failed()
                    return findings
                except Exception as exc:
                    logger.warning(
                        "Safety scan failed: %s", _ascii_text(str(exc))
                    )
                    self._mark_dependency_failed()
                    return findings

                stdout = result.stdout or ""
                stderr = result.stderr or ""
                if result.returncode not in (0, 64):
                    logger.warning(
                        "Safety scan failed (exit %s): %s",
                        result.returncode,
                        _ascii_text(stderr or stdout or "no output", 240),
                    )
                    self._mark_dependency_failed()
                    return findings
                if not stdout.strip():
                    if result.returncode == 64:
                        self._mark_dependency_failed()
                    return findings
                try:
                    entries = parse_safety_output(stdout)
                except Exception as exc:
                    logger.warning(
                        "Failed to parse Safety output: %s",
                        _ascii_text(str(exc) or type(exc).__name__, 240),
                    )
                    self._mark_dependency_failed()
                    return findings
                for entry in entries:
                    findings.append(self._safety_entry_to_finding(entry, repo_path))
            else:
                for dep_path in dep_paths:
                    try:
                        rel_path = self._get_relative_path(str(dep_path), repo_path)
                    except Exception:
                        rel_path = str(dep_path)
                    safety_cmd = ['safety', 'check', '--json', '-r', rel_path]
                    try:
                        result = await asyncio.to_thread(
                            subprocess.run,
                            safety_cmd,
                            capture_output=True,
                            text=True,
                            cwd=repo_path,
                        )
                    except FileNotFoundError:
                        logger.warning(
                            "Safety command not found. Install with: pip install safety"
                        )
                        self._mark_dependency_failed()
                        return findings
                    except Exception as exc:
                        logger.warning(
                            "Dependency scan failed: %s", _ascii_text(str(exc))
                        )
                        self._mark_dependency_failed()
                        return findings

                    stdout = result.stdout or ""
                    if result.returncode not in (0, 1, 64):
                        logger.warning(
                            "Safety check failed for %s (exit %s): %s",
                            rel_path,
                            result.returncode,
                            _ascii_text(result.stderr or stdout or "no output", 240),
                        )
                        self._mark_dependency_failed()
                        return findings
                    if not stdout.strip():
                        if result.returncode not in (0, 1):
                            self._mark_dependency_failed()
                            return findings
                        continue
                    try:
                        entries = parse_safety_output(stdout)
                    except Exception as exc:
                        logger.warning(
                            "Failed to parse Safety output for %s: %s",
                            rel_path,
                            _ascii_text(str(exc) or type(exc).__name__, 240),
                        )
                        self._mark_dependency_failed()
                        return findings
                    for entry in entries:
                        if not entry.get("file"):
                            entry["file"] = rel_path
                        findings.append(
                            self._safety_entry_to_finding(entry, repo_path)
                        )

            logger.info("Dependency scan found %d vulnerable packages", len(findings))

        except Exception as e:
            logger.error("Dependency scan error: %s", _ascii_text(str(e)))
            self._mark_dependency_failed()

        return findings

    @staticmethod
    def _redact_code_snippet(line: str, limit: int = 100) -> str:
        text = line.strip()
        redacted = []
        index = 0
        length = len(text)
        while index < length:
            char = text[index]
            if char not in ("'", '"'):
                redacted.append(char)
                index += 1
                continue
            quote = char
            end = index + 1
            while end < length:
                current = text[end]
                if current == "\\":
                    end += 2
                    continue
                if current == quote or current == "\n":
                    break
                end += 1
            if end < length and text[end] == quote:
                redacted.append(f"{quote}[REDACTED]{quote}")
                index = end + 1
            else:
                redacted.append(text[index:])
                break
        text = "".join(redacted)
        text = re.sub(
            r'(?i)\b(password|passwd|pwd|pass|api[_-]?key|apikey|'
            r'access[_-]?token|secret|token)\b(\s*[:=]\s*)'
            r'(?!["\']?\[REDACTED\])(\S+)',
            lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]",
            text,
        )
        return text[:limit]

    async def _run_code_quality_scan(self, repo_path: str) -> List[Dict[str, Any]]:
        """Run custom code quality and security checks"""
        findings: List[Dict[str, Any]] = []

        try:
            compiled_patterns = [
                (re.compile(pattern_info["pattern"]), pattern_info)
                for pattern_info in _SENSITIVE_PATTERNS
            ]
            root = Path(repo_path)
            if root.is_dir():
                for current_root, dirs, files in os.walk(root):
                    dirs[:] = sorted(
                        d for d in dirs
                        if d.lower() not in _EXCLUDED_SCAN_DIRS
                        and d.lower() not in _TEST_DIR_NAMES
                    )
                    for name in sorted(files):
                        lowered = name.lower()
                        if lowered.startswith("test_") or lowered == "conftest.py":
                            continue
                        if lowered.endswith((
                            "_test.py",
                            ".test.js",
                            ".test.jsx",
                            ".test.ts",
                            ".test.tsx",
                            ".spec.js",
                            ".spec.jsx",
                            ".spec.ts",
                            ".spec.tsx",
                        )):
                            continue
                        file_path = Path(current_root) / name
                        if file_path.suffix.lower() not in _SOURCE_EXTENSIONS:
                            continue
                        try:
                            content = file_path.read_text(
                                encoding="utf-8", errors="ignore"
                            )
                        except OSError as exc:
                            logger.warning(
                                "Error reading file %s: %s",
                                file_path,
                                _ascii_text(str(exc)),
                            )
                            continue
                        for line_num, line in enumerate(content.splitlines(), 1):
                            stripped = line.strip()
                            if not stripped or stripped.startswith(
                                ("#", "//", "/*", "*", "<!--")
                            ):
                                continue
                            for pattern, pattern_info in compiled_patterns:
                                if pattern.search(line):
                                    findings.append({
                                        'title': pattern_info['title'],
                                        'severity': pattern_info['severity'],
                                        'scanner': 'Custom-CodeQuality',
                                        'description': pattern_info['description'],
                                        'file_path': self._get_relative_path(
                                            str(file_path), repo_path
                                        ),
                                        'line_number': line_num,
                                        'rule_id': (
                                            "CUSTOM_"
                                            + pattern_info['title']
                                            .upper()
                                            .replace(' ', '_')
                                        ),
                                        'code_snippet': self._redact_code_snippet(line),
                                        'owasp_category': 'A02:2021 - Cryptographic Failures'
                                    })
            logger.info("Code quality scan found %d issues", len(findings))

        except Exception as e:
            logger.error("Code quality scan error: %s", _ascii_text(str(e)))
            self._mark_stage_failed("sast")
            self._mark_tool_failed("custom")

        return findings

    def _categorize_findings(self, findings: List[Dict[str, Any]]) -> Dict[str, int]:
        """Categorize findings by severity"""
        severity_counts = {
            'critical': 0,
            'high': 0,
            'medium': 0,
            'low': 0,
            'info': 0
        }
        
        for finding in findings:
            severity = finding.get('severity', 'info').lower()
            if severity in severity_counts:
                severity_counts[severity] += 1
        
        return severity_counts
    
    async def _get_repo_metadata(self, repo_path: str) -> Dict[str, Any]:
        """Extract repository metadata"""
        try:
            repo = Repo(repo_path)
            
            # Get latest commit info
            latest_commit = repo.head.commit
            
            return {
                'commit_hash': latest_commit.hexsha,
                'commit_message': latest_commit.message.strip(),
                'commit_author': str(latest_commit.author),
                'commit_date': latest_commit.committed_datetime.isoformat(),
                'branch': repo.active_branch.name if repo.active_branch else 'unknown'
            }
        except Exception as e:
            logger.warning(f"Failed to get repo metadata: {e}")
            return {}
    
    def _count_files(self, repo_path: str) -> Dict[str, int]:
        """Count files by type"""
        counts = {}
        
        try:
            for file_path in Path(repo_path).rglob("*"):
                if file_path.is_file():
                    ext = file_path.suffix.lower()
                    counts[ext] = counts.get(ext, 0) + 1
        except Exception as e:
            logger.warning(f"Error counting files: {e}")
        
        return counts
    
    def _get_relative_path(self, full_path: str, repo_path: str) -> str:
        """Get relative path from repository root using forward slashes."""
        if not full_path:
            return ""
        try:
            return os.path.relpath(full_path, repo_path).replace("\\", "/")
        except Exception:
            return full_path
    
    def _map_bandit_severity(self, bandit_severity: str) -> str:
        """Map Bandit severity to our severity levels"""
        mapping = {
            'HIGH': 'high',
            'MEDIUM': 'medium',
            'LOW': 'low'
        }
        return mapping.get(bandit_severity.upper(), 'low')
    
    def _map_vulnerability_severity(self, advisory: str) -> str:
        """Map vulnerability advisory to severity"""
        advisory_lower = advisory.lower()
        
        if any(word in advisory_lower for word in ['critical', 'severe', 'remote code execution', 'rce']):
            return 'critical'
        elif any(word in advisory_lower for word in ['high', 'dangerous', 'exploit']):
            return 'high'
        elif any(word in advisory_lower for word in ['medium', 'moderate']):
            return 'medium'
        else:
            return 'low'
    
    def _get_owasp_category(self, test_id: str) -> str:
        """Map Bandit test ID to OWASP category"""
        owasp_mapping = {
            'B101': 'A02:2021 - Cryptographic Failures',
            'B102': 'A03:2021 - Injection',
            'B103': 'A05:2021 - Security Misconfiguration',
            'B104': 'A02:2021 - Cryptographic Failures',
            'B105': 'A02:2021 - Cryptographic Failures',
            'B106': 'A02:2021 - Cryptographic Failures',
            'B107': 'A02:2021 - Cryptographic Failures',
            'B108': 'A05:2021 - Security Misconfiguration',
            'B110': 'A06:2021 - Vulnerable and Outdated Components',
            'B201': 'A03:2021 - Injection',
            'B301': 'A05:2021 - Security Misconfiguration',
            'B302': 'A05:2021 - Security Misconfiguration',
            'B303': 'A02:2021 - Cryptographic Failures',
            'B304': 'A02:2021 - Cryptographic Failures',
            'B305': 'A02:2021 - Cryptographic Failures',
            'B306': 'A05:2021 - Security Misconfiguration',
            'B307': 'A03:2021 - Injection',
            'B308': 'A05:2021 - Security Misconfiguration',
            'B309': 'A02:2021 - Cryptographic Failures',
            'B310': 'A06:2021 - Vulnerable and Outdated Components',
            'B311': 'A02:2021 - Cryptographic Failures',
            'B312': 'A05:2021 - Security Misconfiguration',
            'B313': 'A03:2021 - Injection',
            'B314': 'A03:2021 - Injection',
            'B315': 'A03:2021 - Injection',
            'B316': 'A03:2021 - Injection',
            'B317': 'A03:2021 - Injection',
            'B318': 'A03:2021 - Injection',
            'B319': 'A03:2021 - Injection',
            'B320': 'A03:2021 - Injection',
            'B321': 'A05:2021 - Security Misconfiguration',
            'B322': 'A03:2021 - Injection',
            'B323': 'A06:2021 - Vulnerable and Outdated Components',
            'B324': 'A02:2021 - Cryptographic Failures',
            'B325': 'A05:2021 - Security Misconfiguration',
            'B401': 'A03:2021 - Injection',
            'B402': 'A05:2021 - Security Misconfiguration',
            'B403': 'A05:2021 - Security Misconfiguration',
            'B404': 'A06:2021 - Vulnerable and Outdated Components',
            'B405': 'A03:2021 - Injection',
            'B406': 'A03:2021 - Injection',
            'B407': 'A03:2021 - Injection',
            'B408': 'A03:2021 - Injection',
            'B409': 'A03:2021 - Injection',
            'B410': 'A03:2021 - Injection',
            'B411': 'A03:2021 - Injection',
            'B412': 'A03:2021 - Injection',
            'B501': 'A05:2021 - Security Misconfiguration',
            'B502': 'A05:2021 - Security Misconfiguration',
            'B503': 'A05:2021 - Security Misconfiguration',
            'B504': 'A05:2021 - Security Misconfiguration',
            'B505': 'A02:2021 - Cryptographic Failures',
            'B506': 'A05:2021 - Security Misconfiguration',
            'B507': 'A03:2021 - Injection',
            'B601': 'A03:2021 - Injection',
            'B602': 'A03:2021 - Injection',
            'B603': 'A03:2021 - Injection',
            'B604': 'A03:2021 - Injection',
            'B605': 'A05:2021 - Security Misconfiguration',
            'B606': 'A05:2021 - Security Misconfiguration',
            'B607': 'A05:2021 - Security Misconfiguration',
            'B608': 'A03:2021 - Injection',
            'B609': 'A03:2021 - Injection',
            'B610': 'A03:2021 - Injection',
            'B611': 'A03:2021 - Injection',
            'B701': 'A07:2021 - Identification and Authentication Failures',
            'B702': 'A05:2021 - Security Misconfiguration'
        }
        
        return owasp_mapping.get(test_id, 'A05:2021 - Security Misconfiguration')
    
    async def _cleanup(self, repo_path: Optional[str]):
        """Remove a repository clone created inside this scanner's temp dir."""
        if not repo_path:
            return
        try:
            temp_root = os.path.realpath(self.temp_dir)
            candidate = os.path.realpath(repo_path)
            temp_prefix = (
                temp_root if temp_root.endswith(os.sep) else temp_root + os.sep
            )
            if candidate == temp_root or not candidate.startswith(temp_prefix):
                logger.warning(
                    "Refusing to clean up a path outside the scan temp directory"
                )
                return
            if os.path.exists(candidate):
                shutil.rmtree(candidate)
                logger.info("Cleaned up scan temporary directory")
        except Exception as e:
            logger.warning(
                "Failed to clean up scan temporary directory: %s", type(e).__name__
            )
