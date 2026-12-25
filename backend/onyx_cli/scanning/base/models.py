"""
Core Models and Enums for Security Scanning
============================================

This module re-exports core enums from models.base for backward compatibility,
and adds scanning-specific models like Finding, ScanFinding, ScanResult.

IMPORTANT: The canonical enum definitions are in models.base.
This file re-exports them for convenience within the scanning package.
"""

import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

# Import canonical enums from models.base (single source of truth)
from onyx_cli.models import ScannerType, ScanType, utc_now
from onyx_cli.models import (
    SeverityLevel as ScanSeverity,
)
from onyx_cli.models import (
    SeverityLevel as Severity,  # Alias for backward compatibility
)
from onyx_cli.scrub import scrub_text

logger = logging.getLogger(__name__)


# =============================================================================
# Pydantic Models (for API serialization)
# =============================================================================

class ScanFinding(BaseModel):
    """Individual security finding from scanners (Pydantic model for API)."""
    id: str
    title: str
    description: str
    severity: ScanSeverity
    scanner: ScannerType
    file_path: Optional[str] = None
    line_number: Optional[int] = None
    column: Optional[int] = None
    url: Optional[str] = None
    cwe_id: Optional[str] = None
    cve_id: Optional[str] = None
    cvss_score: Optional[float] = None
    evidence: Dict[str, Any] = Field(default_factory=dict)
    remediation: Optional[str] = None
    references: List[str] = Field(default_factory=list)
    owasp: List[str] = Field(default_factory=list)
    code_snippet: Optional[str] = None
    fingerprint: Optional[str] = None
    timestamp: datetime = Field(default_factory=utc_now)
    
    class Config:
        use_enum_values = True


class ScanResult(BaseModel):
    """Complete scan result from a scanner (Pydantic model for API)."""
    scanner: ScannerType
    target: str  # URL or repository path
    scan_id: str
    timestamp: datetime = Field(default_factory=utc_now)
    duration_seconds: float
    findings: List[ScanFinding] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    status: str = "completed"
    error_message: Optional[str] = None
    
    @property
    def critical_count(self) -> int:
        return len([f for f in self.findings if f.severity == ScanSeverity.CRITICAL])
    
    @property
    def high_count(self) -> int:
        return len([f for f in self.findings if f.severity == ScanSeverity.HIGH])
    
    @property
    def summary(self) -> Dict[str, int]:
        """Get finding count summary by severity."""
        summary = {severity.value: 0 for severity in ScanSeverity}
        for finding in self.findings:
            severity_val = finding.severity.value if hasattr(finding.severity, 'value') else finding.severity
            summary[severity_val] = summary.get(severity_val, 0) + 1
        return summary
    
    class Config:
        use_enum_values = True


# =============================================================================
# Dataclass Models (for internal scanner use)
# =============================================================================

_REDACTED_KEYS = {
    "secret",
    "secret_value",
    "raw_secret",
    "match",
    "lines",
    "line_content",
    "code_snippet",
    "snippet",
    "content",
    "password",
    "token",
    "access_token",
    "authorization",
    "private_key",
    "api_key",
}
_SAFE_OUTPUT_KEYS = {"hashed_secret", "secret_hash", "secret_type"}


def sanitize_evidence(value: Any, _depth: int = 0) -> Any:
    """Redact secret-bearing values before persisting raw scanner evidence."""
    if _depth > 8:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        sanitized: Dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            lowered = key_text.lower()
            if (
                lowered in _REDACTED_KEYS
                and lowered not in _SAFE_OUTPUT_KEYS
                and item not in (None, "", [], {})
            ):
                sanitized[key_text] = "[REDACTED]"
            else:
                sanitized[key_text] = sanitize_evidence(item, _depth + 1)
        return sanitized
    if isinstance(value, list):
        return [sanitize_evidence(item, _depth + 1) for item in value]
    if isinstance(value, tuple):
        return [sanitize_evidence(item, _depth + 1) for item in value]
    if isinstance(value, str):
        return scrub_text(value, limit=2000)
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return scrub_text(str(value), limit=500)


def _source_scanner(source: str, scan_type: Any) -> ScannerType:
    raw = str(source or "").strip()
    lowered = raw.lower()
    aliases = {
        "detect-secrets": ScannerType.DETECT_SECRETS,
        "detect_secrets": ScannerType.DETECT_SECRETS,
        "detectsecrets": ScannerType.DETECT_SECRETS,
        "zap": ScannerType.OWASP_ZAP,
        "owasp-zap": ScannerType.OWASP_ZAP,
        "owasp_zap": ScannerType.OWASP_ZAP,
        "owaspzap": ScannerType.OWASP_ZAP,
        "dependency-governance": ScannerType.DEPENDENCY_GOVERNANCE,
        "dependency_governance": ScannerType.DEPENDENCY_GOVERNANCE,
        "dependencygovernance": ScannerType.DEPENDENCY_GOVERNANCE,
        "ai-app": ScannerType.AI_APP,
        "ai_app": ScannerType.AI_APP,
        "ai": ScannerType.AI_APP,
        "aiapp": ScannerType.AI_APP,
        "gitleaks": ScannerType.GITLEAKS,
        "semgrep": ScannerType.SEMGREP,
        "bandit": ScannerType.BANDIT,
        "codeql": ScannerType.CODEQL,
        "nuclei": ScannerType.NUCLEI,
        "trivy": ScannerType.TRIVY,
        "safety": ScannerType.SAFETY,
        "checkov": ScannerType.CHECKOV,
        "sops": ScannerType.SOPS,
        "lynis": ScannerType.LYNIS,
    }
    if lowered in aliases:
        return aliases[lowered]
    scan_type_value = getattr(scan_type, "value", str(scan_type or "")).lower()
    fallback = {
        "secrets": ScannerType.GITLEAKS,
        "sca": ScannerType.SAFETY,
        "dependencies": ScannerType.SAFETY,
        "iac": ScannerType.CHECKOV,
        "container": ScannerType.TRIVY,
        "dast": ScannerType.NUCLEI,
        "pentest": ScannerType.NUCLEI,
        "sast": ScannerType.SEMGREP,
    }
    return fallback.get(scan_type_value, ScannerType.SEMGREP)


def _first_int(location: Dict[str, Any], *keys: str) -> Optional[int]:
    for key in keys:
        value = location.get(key)
        if value in (None, ""):
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return None


def _cvss_score(value: Any) -> Optional[float]:
    if value in (None, "", {}, []):
        return None
    if isinstance(value, dict):
        for entry in value.values():
            score = _cvss_score(entry)
            if score is not None:
                return score
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    if isinstance(value, list):
        for entry in value:
            score = _cvss_score(entry)
            if score is not None:
                return score
    return None


def _clean_references(value: Any) -> List[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item) for item in value if isinstance(item, str) and item.strip()]


@dataclass
class Finding:
    """
    Normalized finding schema for internal scanner use.
    
    This dataclass is used within scanner implementations for efficient
    data handling. Convert to ScanFinding for API responses.
    """
    id: str
    source: str  # Scanner that generated the finding
    rule_id: str
    title: str
    description: str
    severity: Severity
    confidence: str
    location: Dict[str, Any]  # file, line, column, url, etc.
    cwe: Optional[str] = None
    cve: Optional[str] = None
    recommendation: Optional[str] = None
    scan_type: ScanType = ScanType.SAST
    raw_output: Optional[Dict] = None
    timestamp: str = None
    suppressed: bool = False
    suppression_reason: Optional[str] = None
    references: List[str] = field(default_factory=list)
    owasp: List[str] = field(default_factory=list)
    cvss: Optional[Any] = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = utc_now().isoformat()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization with redacted evidence."""
        data = asdict(self)
        data["raw_output"] = sanitize_evidence(self.raw_output or {})
        return data
    
    def to_scan_finding(self) -> ScanFinding:
        """Convert to ScanFinding Pydantic model for API responses."""
        # Map internal Severity to ScanSeverity
        severity_map = {
            Severity.CRITICAL: ScanSeverity.CRITICAL,
            Severity.HIGH: ScanSeverity.HIGH,
            Severity.MEDIUM: ScanSeverity.MEDIUM,
            Severity.LOW: ScanSeverity.LOW,
            Severity.INFO: ScanSeverity.INFO,
        }
        location = self.location or {}
        line = _first_int(location, "line", "line_start", "line_number")
        column = _first_int(location, "column", "col_start", "col")
        raw_owasp = getattr(self, "owasp", []) or []
        if isinstance(raw_owasp, str):
            raw_owasp = [raw_owasp]
        owasp = [str(item) for item in raw_owasp] if isinstance(raw_owasp, (list, tuple)) else []

        return ScanFinding(
            id=self.id,
            title=self.title,
            description=self.description,
            severity=severity_map.get(self.severity, ScanSeverity.MEDIUM),
            scanner=_source_scanner(self.source, self.scan_type),
            file_path=(
                location.get("file")
                or location.get("file_path")
                or location.get("target")
            ),
            line_number=line,
            column=column,
            url=location.get("url"),
            cwe_id=self.cwe,
            cve_id=self.cve,
            cvss_score=_cvss_score(getattr(self, "cvss", None)),
            evidence=sanitize_evidence(self.raw_output or {}),
            remediation=self.recommendation,
            references=_clean_references(getattr(self, "references", [])),
            owasp=owasp,
        )


@dataclass 
class ScanMetrics:
    """Metrics collected during a scan operation."""
    files_scanned: int = 0
    lines_of_code: int = 0
    scan_duration_seconds: float = 0.0
    memory_used_mb: float = 0.0
    findings_count: int = 0
    errors_count: int = 0
    findings_by_severity: Dict[str, int] = field(default_factory=dict)
    findings_by_source: Dict[str, int] = field(default_factory=dict)
