"""
Nuclei Pentest Scanner
======================

Penetration testing using Nuclei vulnerability scanner with templates.
"""

import asyncio
import json
import logging
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from onyx_cli.scrub import scrub_text

from ..base.config import ScanConfig
from ..base.exceptions import ScannerError, TargetNotAllowedError
from ..base.models import Finding, ScanType, Severity, sanitize_evidence
from ..base.scope import is_target_allowed
from .base_scanner import BaseScanner

logger = logging.getLogger(__name__)

_REDACTED_RESULT_KEYS = {
    "request",
    "response",
    "raw",
    "extracted-results",
    "extracted_results",
    "curl-command",
}

# Bounded, low-request HTTP templates used when the caller does not provide an
# explicit template set. Running the full nuclei-templates archive sends
# thousands of intrusive requests and cannot complete within a local scan.
DEFAULT_NUCLEI_TEMPLATE_IDS = (
    "http-missing-security-headers",
    "cookies-without-httponly",
    "cookies-without-secure",
    "weak-csp-detect",
    "weak-hsts-detect",
    "csp-script-src-wildcard",
    "directory-listing-no-host-header",
    "git-config",
    "exposed-gitignore",
    "exposed-svn",
    "exposed-hg",
    "aws-credentials",
    "htpasswd-detection",
    "docker-registry",
    "exposed-docker-api",
    "openapi",
    "browserconfig-xml",
    "laravel-log-file",
    "git-exposure",
    "git-logs-exposure",
    "backup-directory-listing",
)

DEFAULT_NUCLEI_EXCLUDE_TAGS = (
    "dos",
    "fuzz",
    "fuzzing",
    "bruteforce",
    "intrusive",
    "oast",
    "authenticated",
    "default-login",
    "credential-stuffing",
    "token-spray",
    "headless",
)

DEFAULT_NUCLEI_MAX_TIME = "300s"


def _first_string(value: Any) -> Optional[str]:
    if isinstance(value, (list, tuple)):
        for item in value:
            found = _first_string(item)
            if found:
                return found
        return None
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_cwe(value: Any) -> Optional[str]:
    if isinstance(value, (list, tuple)):
        for item in value:
            normalized = _normalize_cwe(item)
            if normalized:
                return normalized
        return None
    text = _first_string(value)
    if not text:
        return None
    match = re.search(r"(?i)\bcwe[-_ ]?(\d+)\b", text)
    if match:
        return f"CWE-{match.group(1)}"
    if text.isdigit():
        return f"CWE-{text}"
    return text.upper()


class NucleiScanner(BaseScanner):
    """
    Nuclei vulnerability scanner for penetration testing.

    Uses Nuclei templates to detect vulnerabilities, misconfigurations,
    and security issues in web applications.
    """

    SCANNER_NAME = "nuclei"
    SCANNER_TYPE = ScanType.PENTEST

    def __init__(self, config: ScanConfig = None):
        super().__init__(config)
        self.nuclei_path = self.config.nuclei_path

    async def scan(self, target: str, scan_id: str, **kwargs) -> List[Finding]:
        """Perform pentest scan with Nuclei."""
        self.log_scan_start(target, scan_id)
        start_time = asyncio.get_event_loop().time()
        findings: List[Finding] = []

        if not self._is_target_allowed(target):
            raise TargetNotAllowedError(target, self.SCANNER_NAME)

        work_dir = tempfile.mkdtemp(prefix="onyx-nuclei-")
        output_file = str(Path(work_dir) / "results.jsonl")
        try:
            cmd = self._build_command(target, output_file, **kwargs)
            stdout, stderr, return_code = await self.run_command(cmd)

            if return_code != 0:
                detail = scrub_text(stderr or stdout or "no output", limit=240)
                raise ScannerError(
                    f"Nuclei scan failed (exit {return_code}): {detail}",
                    scanner_name=self.SCANNER_NAME,
                )
            output_path = Path(output_file)
            has_output = output_path.is_file() and output_path.stat().st_size > 0
            if has_output:
                findings = self._parse_nuclei_output(output_file, scan_id)

        except Exception as e:
            self.log_scan_error(scan_id, e)
            raise
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

        duration = asyncio.get_event_loop().time() - start_time
        self.log_scan_complete(scan_id, len(findings), duration)
        return findings

    async def is_available(self) -> bool:
        """Check if Nuclei is available."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.nuclei_path, "-version"],
                timeout=30
            )
            return code == 0
        except Exception:
            return False

    async def get_version(self) -> str:
        """Get Nuclei version."""
        try:
            stdout, stderr, code = await self.run_command(
                [self.nuclei_path, "-version"],
                timeout=30
            )
            if code == 0:
                output = "\n".join(part for part in (stdout, stderr) if part)
                output = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", output)
                for line in output.splitlines():
                    if "nuclei" in line.lower():
                        match = re.search(r"v?\d+\.\d+\.\d+", line)
                        return match.group(0) if match else line.strip()
                match = re.search(r"v?\d+\.\d+\.\d+", output)
                if match:
                    return match.group(0)
            return "unknown"
        except Exception:
            return "unknown"

    def _is_target_allowed(self, target_url: str) -> bool:
        """Check if target is in allowlist."""
        return is_target_allowed(target_url, self.config.dast_target_allowlist)

    def _build_command(
        self,
        target: str,
        output_file: str,
        **kwargs
    ) -> List[str]:
        """Build Nuclei command with options."""
        rate_limit = max(1, int(float(self.config.dast_rate_limit or 2)))
        cmd = [
            self.nuclei_path,
            "-target", target,
            "-jsonl",
            "-o", output_file,
            "-rate-limit", str(rate_limit),
            "-timeout", "10",
            "-retries", "0",
            "-no-color",
            "-disable-update-check",
            "-no-interactsh",
            "-omit-raw",
            "-omit-template",
            "-pt", "http",
            "-etags", ",".join(DEFAULT_NUCLEI_EXCLUDE_TAGS),
            "-mt", str(
                kwargs.get("max_time") or DEFAULT_NUCLEI_MAX_TIME
            ),
        ]

        templates = kwargs.get("templates")
        if templates:
            if isinstance(templates, str):
                templates = [templates]
            cmd.extend(["-t", ",".join(str(item) for item in templates)])
        else:
            cmd.extend(["-id", ",".join(DEFAULT_NUCLEI_TEMPLATE_IDS)])

        if kwargs.get('severity'):
            severity = kwargs["severity"]
            if isinstance(severity, (list, tuple)):
                severity = ",".join(str(item) for item in severity)
            cmd.extend(["-s", str(severity)])

        return cmd

    def _redact_text(self, value: Any, limit: int = 500) -> str:
        if value is None:
            return ""
        return scrub_text(str(value), limit=limit)

    def _scrub_value(self, value: Any, _depth: int = 0) -> Any:
        if _depth > 8:
            return "[TRUNCATED]"
        if isinstance(value, dict):
            result: Dict[str, Any] = {}
            for key, item in value.items():
                key_text = str(key)
                if key_text.lower() in _REDACTED_RESULT_KEYS and item not in (
                    None, "", [], {},
                ):
                    result[key_text] = "[REDACTED]"
                else:
                    result[key_text] = self._scrub_value(item, _depth + 1)
            return result
        if isinstance(value, list):
            return [self._scrub_value(item, _depth + 1) for item in value]
        if isinstance(value, str):
            return self._redact_text(value, limit=1000)
        return value

    def _parse_nuclei_output(self, output_file: str, scan_id: str) -> List[Finding]:
        """Parse Nuclei JSONL output strictly."""
        findings: List[Finding] = []
        try:
            with open(output_file, 'r', encoding='utf-8', errors='replace') as f:
                for line_num, line in enumerate(f):
                    if not line.strip():
                        continue
                    try:
                        result = json.loads(line)
                    except json.JSONDecodeError as exc:
                        detail = scrub_text(str(exc), limit=160)
                        raise ScannerError(
                            f"Nuclei output parse failed at line {line_num + 1}: {detail}",
                            scanner_name=self.SCANNER_NAME,
                        ) from exc
                    if not isinstance(result, dict):
                        continue
                    finding = self._create_finding(result, scan_id, len(findings))
                    if finding:
                        findings.append(finding)
        except ScannerError:
            raise
        except OSError as exc:
            detail = scrub_text(str(exc), limit=160) or type(exc).__name__
            raise ScannerError(
                f"Could not read Nuclei output: {detail}",
                scanner_name=self.SCANNER_NAME,
            ) from exc
        return findings

    def _create_finding(
        self,
        result: Dict[str, Any],
        scan_id: str,
        index: int
    ) -> Optional[Finding]:
        """Create a Finding from Nuclei result."""
        try:
            info = result.get("info") if isinstance(result.get("info"), dict) else {}
            classification = (
                info.get("classification")
                if isinstance(info.get("classification"), dict)
                else {}
            )
            description = info.get("description", "")
            if isinstance(description, (list, tuple)):
                description = " ".join(str(item) for item in description)
            remediation = info.get("remediation", "")
            if isinstance(remediation, (list, tuple)):
                remediation = " ".join(str(item) for item in remediation)

            matched_at = self._redact_text(result.get("matched-at", ""), limit=500)
            safe_raw = sanitize_evidence(self._scrub_value(result))
            finding = Finding(
                id=f"nuclei-{scan_id}-{index}",
                source="nuclei",
                rule_id=str(result.get("template-id", "unknown")),
                title=str(info.get("name", "Unknown Template")),
                description=str(description or ""),
                severity=self._normalize_nuclei_severity(
                    info.get("severity", "low")
                ),
                confidence="HIGH",
                location={
                    "url": matched_at,
                    "template": str(result.get("template", "")),
                    "matcher": str(result.get("matcher-name", ""))
                },
                recommendation=str(remediation or ""),
                scan_type=ScanType.PENTEST,
                raw_output=safe_raw
            )

            finding.cwe = _normalize_cwe(classification.get("cwe-id"))
            finding.cve = _first_string(classification.get("cve-id"))
            return finding

        except Exception as e:
            logger.error("Failed to create finding from Nuclei result: %s", e)
            return None

    def _normalize_nuclei_severity(self, nuclei_severity: Any) -> Severity:
        """Normalize Nuclei severity to standard levels."""
        severity_map = {
            "critical": Severity.CRITICAL,
            "high": Severity.HIGH,
            "medium": Severity.MEDIUM,
            "low": Severity.LOW,
            "info": Severity.INFO
        }
        return severity_map.get(str(nuclei_severity).strip().lower(), Severity.LOW)
