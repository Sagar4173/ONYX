"""
Semgrep SAST Scanner
====================

Static Application Security Testing using Semgrep for multi-language support.
"""

import asyncio
import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from ..base.config import ScanConfig
from ..base.models import Finding, ScanType, Severity, sanitize_evidence
from .base_scanner import BaseScanner
from .diagnostics import extract_failure_detail

logger = logging.getLogger(__name__)

# Legacy pysemgrep (1.50.x) reads an explicit ignore file from this internal
# environment variable instead of `.semgrepignore` in the current directory.
# Newer releases ignore the variable and use `.semgrepignore` files directly.
EXPLICIT_SEMGREPIGNORE_ENV = "SEMGREP_R2C_INTERNAL_EXPLICIT_SEMGREPIGNORE"


class SemgrepScanner(BaseScanner):
    """
    Semgrep Static Application Security Testing scanner.
    
    A fast, open-source static analysis tool for finding bugs and 
    enforcing code standards. Supports many languages including
    Python, JavaScript, TypeScript, Java, Go, Ruby, and more.
    """
    
    SCANNER_NAME = "semgrep"
    SCANNER_TYPE = ScanType.SAST
    SUPPORTED_LANGUAGES = [
        "python", "javascript", "typescript", "java", "go", 
        "ruby", "php", "c", "cpp", "csharp", "rust", "scala", "kotlin"
    ]
    
    def __init__(self, config: ScanConfig = None):
        super().__init__(config)
        self.semgrep_path = getattr(config, 'semgrep_path', 'semgrep')
        self.custom_rules_path = getattr(config, 'custom_rules_path', None)
        self._capabilities: Optional[Set[str]] = None

    async def _detect_capabilities(self) -> Set[str]:
        """Detect which Semgrepignore isolation flags this CLI supports."""
        if self._capabilities is not None:
            return self._capabilities
        text = ""
        try:
            timeout = max(1, min(30, int(self.config.semgrep_timeout or 30)))
            stdout, stderr, _ = await self.run_command(
                [self.semgrep_path, "scan", "--help"],
                timeout=timeout,
            )
            text = f"{stdout or ''}\n{stderr or ''}"
        except Exception:
            text = ""
        capabilities: Set[str] = set()
        if "--x-ignore-semgrepignore-files" in text:
            capabilities.add("ignore-files")
        if "--project-root" in text:
            capabilities.add("project-root")
        if "--novcs" in text:
            capabilities.add("novcs")
        self._capabilities = capabilities
        return capabilities

    async def _isolation_args(self, target: str) -> List[str]:
        """Return CLI flags that keep repository ignore files from hiding source."""
        capabilities = await self._detect_capabilities()
        if "ignore-files" in capabilities:
            return ["--x-ignore-semgrepignore-files"]
        if (
            "project-root" in capabilities
            and target
            and "://" not in target
            and not target.startswith("-")
        ):
            try:
                path = Path(target).resolve()
                root = path.parent if path.is_file() else path
            except OSError:
                return []
            args = ["--project-root", str(root)]
            if "novcs" in capabilities:
                args.append("--novcs")
            return args
        return []
    
    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        """
        Perform SAST scan with Semgrep.
        
        Args:
            target: Path to code to scan
            scan_id: Unique scan identifier
            **kwargs: Additional options
                - rules: Rule config (auto, p/security-audit, p/owasp-top-ten, etc.)
                - exclude: List of paths to exclude
                
        Returns:
            List of security findings
        """
        self.log_scan_start(target, scan_id)
        start_time = asyncio.get_event_loop().time()
        findings = []
        ignore_path: Optional[Path] = None
        
        try:
            # Build Semgrep command
            cmd = self._build_command(target, **kwargs)
            isolation_args = await self._isolation_args(target)
            if isolation_args:
                cmd = cmd[:-1] + isolation_args + [cmd[-1]]

            # Legacy pysemgrep versions only read ignore rules from the
            # current directory or this explicit env var. Point it at an
            # empty trusted temp file so repository config cannot narrow the
            # scan; newer releases ignore the variable and use the CLI flags
            # detected above instead.
            fd, ignore_name = tempfile.mkstemp(
                prefix="onyx-semgrepignore-", suffix=".ignore"
            )
            try:
                os.close(fd)
            except OSError:
                # Malformed or unavailable input; ignore this recoverable error and continue.
                pass
            ignore_path = Path(ignore_name)
            extra_env = {EXPLICIT_SEMGREPIGNORE_ENV: str(ignore_path)}

            # Run Semgrep
            stdout, stderr, return_code = await self.run_command(
                cmd, 
                timeout=self.config.semgrep_timeout,
                env=extra_env,
            )

            if kwargs.get("strict"):
                if return_code != 0:
                    detail = extract_failure_detail(stderr, stdout, limit=200)
                    raise RuntimeError(
                        f"Semgrep exited with code {return_code}"
                        + (f": {detail}" if detail else "")
                    )
                if not (stdout or "").strip():
                    raise RuntimeError("Semgrep produced no output")
                try:
                    report = json.loads(stdout)
                except json.JSONDecodeError as exc:
                    raise RuntimeError(
                        "Semgrep produced unparseable JSON output"
                    ) from exc
                errors = report.get("errors") or []
                fatal_errors = [
                    error
                    for error in errors
                    if not (
                        isinstance(error, dict)
                        and str(error.get("level", "")).strip().lower() == "warn"
                    )
                ]
                if fatal_errors:
                    first = fatal_errors[0]
                    first_detail = ""
                    if isinstance(first, dict):
                        first_detail = str(
                            first.get("message") or first.get("type") or ""
                        ).strip()
                    raise RuntimeError(
                        f"Semgrep reported {len(fatal_errors)} scan error(s)"
                        + (f": {first_detail[:160]}" if first_detail else "")
                    )

            # Parse JSON output
            if stdout:
                findings = self._parse_semgrep_output(stdout, scan_id, target)
            
        except Exception as e:
            self.log_scan_error(scan_id, e)
            raise
        finally:
            if ignore_path is not None:
                try:
                    ignore_path.unlink(missing_ok=True)
                except OSError:
                    # Malformed or unavailable input; ignore this recoverable error and continue.
                    pass
        
        duration = asyncio.get_event_loop().time() - start_time
        self.log_scan_complete(scan_id, len(findings), duration)
        
        return findings
    
    async def is_available(self) -> bool:
        """Check if Semgrep is available."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.semgrep_path, "--version"],
                timeout=30
            )
            return code == 0
        except Exception:
            return False
    
    async def get_version(self) -> str:
        """Get Semgrep version."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.semgrep_path, "--version"],
                timeout=30
            )
            return stdout.strip() if code == 0 else "unknown"
        except Exception:
            return "unknown"
    
    def _build_command(self, target: str, **kwargs) -> List[str]:
        """Build Semgrep command with options."""
        cmd = [
            self.semgrep_path,
            "--json",
            "-q",  # Quiet mode
            "--metrics=off",
            "--disable-version-check",
        ]
        
        # Rule configuration
        rules = kwargs.get('rules', 'auto')
        if rules == 'custom' and self.custom_rules_path:
            cmd.extend(["--config", self.custom_rules_path])
        elif rules:
            cmd.extend(["--config", rules])
        
        if kwargs.get("disable_nosem"):
            cmd.append("--disable-nosem")
        if kwargs.get("no_git_ignore"):
            cmd.append("--no-git-ignore")

        # Exclude patterns
        for pattern in kwargs.get('exclude', []):
            cmd.extend(["--exclude", pattern])
        
        for pattern in self.config.sast_exclude_patterns:
            # Semgrep 1.182.1 on Windows fails to enumerate target files when
            # given the `**/.git/**` form, while the gitignore-style `.git`
            # excludes .git directories at any depth on every platform.
            if pattern == "**/.git/**":
                pattern = ".git"
            cmd.extend(["--exclude", pattern])
        
        # Add target
        cmd.append(target)
        
        return cmd
    
    def _parse_semgrep_output(
        self, 
        output: str, 
        scan_id: str, 
        repo_path: str
    ) -> List[Finding]:
        """Parse Semgrep JSON output."""
        findings = []
        
        try:
            data = json.loads(output)
            
            for idx, result in enumerate(data.get("results", [])):
                finding = self._create_finding(result, scan_id, idx, repo_path)
                if finding:
                    findings.append(finding)
                    
            # Log errors if any
            for error in data.get("errors", []):
                logger.warning(f"Semgrep error: {error.get('message', 'Unknown error')}")
                    
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Semgrep JSON output: {e}")
        except Exception as e:
            logger.error(f"Error parsing Semgrep output: {e}")
        
        return findings
    
    def _create_finding(
        self, 
        result: Dict[str, Any], 
        scan_id: str, 
        index: int,
        repo_path: str
    ) -> Optional[Finding]:
        """Create a Finding from Semgrep result."""
        try:
            # Get relative file path
            file_path = result.get("path", "")
            try:
                file_path = str(Path(file_path).relative_to(repo_path))
            except ValueError:
                # Malformed or unavailable input; ignore this recoverable error and continue.
                pass
            
            # Get metadata
            extra = result.get("extra", {}) or {}
            metadata = extra.get("metadata", {}) or {}
            start = result.get("start", {}) or {}
            end = result.get("end", {}) or {}

            cwe_value = metadata.get("cwe", [])
            if isinstance(cwe_value, list):
                cwe = cwe_value[0] if cwe_value else None
            elif cwe_value:
                cwe = str(cwe_value)
            else:
                cwe = None

            owasp_value = metadata.get("owasp", [])
            if isinstance(owasp_value, str):
                owasp = [owasp_value]
            elif isinstance(owasp_value, list):
                owasp = [str(item) for item in owasp_value]
            else:
                owasp = []

            refs_value = metadata.get("references", [])
            if isinstance(refs_value, str):
                refs = [refs_value]
            elif isinstance(refs_value, list):
                refs = [str(item) for item in refs_value if item]
            else:
                refs = []

            raw_output = dict(result)
            raw_extra = dict(extra)
            raw_extra.pop("lines", None)
            raw_output["extra"] = sanitize_evidence(raw_extra)
            
            finding = Finding(
                id=f"semgrep-{scan_id}-{index}",
                source="semgrep",
                rule_id=result.get("check_id", "UNKNOWN"),
                title=self._get_title(result),
                description=extra.get("message", "Security issue detected"),
                severity=self._normalize_semgrep_severity(
                    extra.get("severity", "WARNING")
                ),
                confidence=str(metadata.get("confidence", "MEDIUM")),
                location={
                    "file": file_path,
                    "line": start.get("line", 0),
                    "line_start": start.get("line", 0),
                    "line_end": end.get("line", 0),
                    "col_start": start.get("col", 0),
                    "col_end": end.get("col", 0)
                },
                recommendation=self._get_fix(result),
                scan_type=ScanType.SAST,
                raw_output=raw_output,
                cwe=cwe,
                references=refs,
                owasp=owasp,
                cvss=metadata.get("cvss"),
            )
            
            return finding
            
        except Exception as e:
            logger.error(f"Failed to create finding from Semgrep result: {e}")
            return None
    
    def _get_title(self, result: Dict[str, Any]) -> str:
        """Extract title from Semgrep result."""
        check_id = result.get("check_id", "")
        # Extract readable name from rule ID
        parts = check_id.split(".")
        if parts:
            return parts[-1].replace("-", " ").replace("_", " ").title()
        return "Security Issue"
    
    def _get_fix(self, result: Dict[str, Any]) -> str:
        """Get fix information from Semgrep result."""
        extra = result.get("extra", {})
        
        # Check for automated fix
        if extra.get("fix"):
            return f"Suggested fix: {extra['fix']}"
        
        # Check for fix_regex
        if extra.get("fix_regex"):
            return "A regex-based fix is available. Review and apply manually."
        
        # Check metadata for guidance
        metadata = extra.get("metadata", {})
        if metadata.get("fix"):
            return metadata["fix"]
        
        return "Review the finding and apply appropriate security measures."
    
    def _normalize_semgrep_severity(self, semgrep_severity: str) -> Severity:
        """Normalize Semgrep severity to standard levels."""
        severity_map = {
            "CRITICAL": Severity.CRITICAL,
            "ERROR": Severity.HIGH,
            "WARNING": Severity.MEDIUM,
            "INFO": Severity.LOW,
        }
        return severity_map.get(
            str(semgrep_severity or "").upper(), Severity.MEDIUM
        )
