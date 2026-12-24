"""
Checkov IaC Scanner
===================

Infrastructure as Code security scanning using Checkov.
"""

import asyncio
import json
import logging
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from onyx_cli.scrub import scrub_text

from ..base.config import ScanConfig
from ..base.exceptions import ScannerError
from ..base.models import Finding, ScanType, Severity, sanitize_evidence
from .base_scanner import BaseScanner

logger = logging.getLogger(__name__)


class CheckovScanner(BaseScanner):
    """
    Checkov Infrastructure as Code security scanner.

    Scans Terraform, CloudFormation, Kubernetes, Docker, and other IaC files
    for security misconfigurations.
    """

    SCANNER_NAME = "checkov"
    SCANNER_TYPE = ScanType.IAC
    SUPPORTED_FRAMEWORKS = ["terraform", "cloudformation", "kubernetes", "dockerfile", "arm", "bicep"]
    FRAMEWORK_ALIASES = {"docker": "dockerfile"}

    def __init__(self, config: ScanConfig = None):
        super().__init__(config)
        self.checkov_path = self.config.checkov_path

    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        """Perform IaC scan with Checkov."""
        self.log_scan_start(target, scan_id)
        start_time = asyncio.get_event_loop().time()
        findings: List[Finding] = []
        work_dir = tempfile.mkdtemp(prefix="onyx-checkov-")
        output_file = str(Path(work_dir) / "results.json")
        trusted_config = Path(work_dir) / "onyx-checkov-config.yaml"

        try:
            # Checkov auto-loads .checkov.yaml/.checkov.yml from the scanned
            # directory and cwd. An explicit config file ignores those files.
            trusted_config.write_text("{}\n", encoding="utf-8")
            cmd = self._build_command(
                target,
                output_file,
                config_file=str(trusted_config),
                **kwargs,
            )
            target_path = Path(target)
            scan_cwd = str(target_path.resolve()) if target_path.is_dir() else None
            stdout, stderr, return_code = await self.run_command(cmd, cwd=scan_cwd)

            if return_code not in (0, 1):
                detail = scrub_text(stderr or stdout or "no output", limit=240)
                raise ScannerError(
                    f"Checkov scan failed (exit {return_code}): {detail}",
                    scanner_name=self.SCANNER_NAME,
                )

            findings = self._parse_checkov_output(output_file, scan_id)

        except Exception as e:
            self.log_scan_error(scan_id, e)
            raise
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

        duration = asyncio.get_event_loop().time() - start_time
        self.log_scan_complete(scan_id, len(findings), duration)
        return findings

    async def is_available(self) -> bool:
        """Check if Checkov is available."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.checkov_path, "--version"],
                timeout=30
            )
            return code == 0
        except Exception:
            return False

    async def get_version(self) -> str:
        """Get Checkov version."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.checkov_path, "--version"],
                timeout=30
            )
            return stdout.strip() if code == 0 else "unknown"
        except Exception:
            return "unknown"

    def _build_command(
        self,
        target: str,
        output_file: str,
        **kwargs
    ) -> List[str]:
        """Build Checkov command with options."""
        cmd = [
            self.checkov_path,
            "-d", target,
            "--output", "json",
            "--output-file-path", output_file,
            "--quiet",
            "--compact"
        ]

        config_file = kwargs.get("config_file")
        if config_file:
            cmd.extend(["--config-file", str(config_file)])

        frameworks = kwargs.get('frameworks') or self.config.iac_frameworks
        normalized_frameworks: List[str] = []
        for framework in frameworks or []:
            name = str(framework).strip().lower()
            if not name:
                continue
            name = self.FRAMEWORK_ALIASES.get(name, name)
            if name not in normalized_frameworks:
                normalized_frameworks.append(name)
        if normalized_frameworks:
            cmd.extend(["--framework"] + normalized_frameworks)

        for policy_path in self.config.iac_custom_policies:
            cmd.extend(["--external-checks-dir", policy_path])

        if kwargs.get('skip_checks'):
            cmd.extend(["--skip-check", ",".join(kwargs['skip_checks'])])

        return cmd

    def _read_results(self, output_file: str) -> Any:
        direct = Path(output_file)
        candidates = [
            direct,
            direct / "results_json.json",
            direct.parent / "results_json.json",
        ]
        results_file = next((path for path in candidates if path.is_file()), None)
        if results_file is None:
            raise ScannerError(
                "Checkov output file not found",
                scanner_name=self.SCANNER_NAME,
            )
        try:
            with open(results_file, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            detail = scrub_text(str(exc), limit=200) or type(exc).__name__
            raise ScannerError(
                f"Failed to parse Checkov JSON output: {detail}",
                scanner_name=self.SCANNER_NAME,
            ) from exc

    def _iter_failed_checks(self, data: Any) -> Iterable[Dict[str, Any]]:
        if isinstance(data, list):
            for item in data:
                yield from self._iter_failed_checks(item)
            return
        if not isinstance(data, dict):
            return
        if "failed_checks" in data and isinstance(data["failed_checks"], list):
            for check in data["failed_checks"]:
                if isinstance(check, dict):
                    yield check
            return
        results = data.get("results")
        if isinstance(results, list):
            yield from self._iter_failed_checks(results)
            return
        if isinstance(results, dict):
            if "failed_checks" in results:
                yield from self._iter_failed_checks(results)
                return
            for value in results.values():
                if isinstance(value, (list, dict)):
                    yield from self._iter_failed_checks(value)
            return
        # Multi-framework mapping keyed by framework/check type.
        for key, value in data.items():
            if key in ("summary", "check_type", "results"):
                continue
            if isinstance(value, (list, dict)):
                yield from self._iter_failed_checks(value)

    def _parse_checkov_output(self, output_file: str, scan_id: str) -> List[Finding]:
        """Parse Checkov JSON output."""
        data = self._read_results(output_file)
        findings: List[Finding] = []
        for idx, check in enumerate(self._iter_failed_checks(data)):
            finding = self._create_finding(check, scan_id, idx)
            if finding:
                findings.append(finding)
        return findings

    def _create_finding(
        self,
        check: Dict[str, Any],
        scan_id: str,
        index: int
    ) -> Optional[Finding]:
        """Create a Finding from Checkov check result."""
        try:
            line_range = check.get("file_line_range") or []
            if not isinstance(line_range, (list, tuple)):
                line_range = []
            start_line = (
                (line_range[0] if len(line_range) > 0 else None)
                or check.get("line_start")
                or check.get("start_line")
                or 0
            )
            end_line = (
                (line_range[1] if len(line_range) > 1 else None)
                or check.get("line_end")
                or check.get("end_line")
            )
            file_path = (
                check.get("file_path")
                or check.get("repo_file_path")
                or check.get("file_abs_path")
                or ""
            )
            severity_raw = check.get("severity", "MEDIUM")
            if not isinstance(severity_raw, str):
                severity_raw = str(severity_raw)

            finding = Finding(
                id=f"checkov-{scan_id}-{index}",
                source="checkov",
                rule_id=str(check.get("check_id", "unknown")),
                title=check.get("check_name", "Unknown Check"),
                description=check.get("description", ""),
                severity=self._normalize_checkov_severity(severity_raw),
                confidence="HIGH",
                location={
                    "file": file_path,
                    "line": int(start_line) if str(start_line).isdigit() else 0,
                    "end_line": int(end_line) if str(end_line).isdigit() else end_line,
                    "resource": check.get("resource", ""),
                    "framework": check.get("check_type", "")
                },
                recommendation=check.get("guideline", ""),
                scan_type=ScanType.IAC,
                raw_output=sanitize_evidence(check)
            )
            return finding

        except Exception as e:
            logger.error(f"Failed to create finding from Checkov result: {e}")
            return None

    def _normalize_checkov_severity(self, checkov_severity: str) -> Severity:
        """Normalize Checkov severity to standard levels."""
        severity_map = {
            "CRITICAL": Severity.CRITICAL,
            "HIGH": Severity.HIGH,
            "MEDIUM": Severity.MEDIUM,
            "LOW": Severity.LOW,
            "INFO": Severity.INFO
        }
        return severity_map.get(str(checkov_severity).upper(), Severity.MEDIUM)

    def has_iac_files(self, repo_path: str) -> bool:
        """Check if repository has IaC files."""
        iac_patterns = [
            "*.tf",
            "*.yaml",
            "*.yml",
            "Dockerfile",
            "docker-compose*.yml",
            "*.bicep",
            "*.json"
        ]
        for pattern in iac_patterns:
            if list(Path(repo_path).rglob(pattern)):
                return True
        return False
