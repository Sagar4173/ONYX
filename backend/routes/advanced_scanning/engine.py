import copy
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from services.scanning.base import ScanConfig
from services.scanning.engine import ScanOrchestrator

scanner_orchestrator = None

_LIST_OVERRIDE_KEYS = frozenset({
    "sast_languages",
    "sast_exclude_patterns",
    "iac_frameworks",
})
_INT_OVERRIDE_LIMITS = {
    "max_concurrent_scans": (1, 10),
    "scan_timeout": (30, 7200),
    "dast_max_depth": (1, 10),
    "semgrep_timeout": (1, 3600),
}
_MAX_OVERRIDE_LIST_ITEMS = 100
_MAX_OVERRIDE_ITEM_LENGTH = 200
_SAFE_CONFIG_OVERRIDE_KEYS = frozenset(
    {*_LIST_OVERRIDE_KEYS, *_INT_OVERRIDE_LIMITS, "dast_rate_limit"}
)


def get_scanner_engine():
    global scanner_orchestrator
    if scanner_orchestrator is None:
        config = ScanConfig(
            max_concurrent_scans=3,
            scan_timeout=1800,
            dast_target_allowlist=get_allowed_targets(),
            dast_rate_limit=2.0,
            sast_languages=["python", "javascript", "java", "go", "csharp", "cpp"],
            iac_frameworks=["terraform", "cloudformation", "kubernetes", "dockerfile"],
            suppression_file=".security-suppressions.yaml",
            allow_inline_suppressions=True
        )
        scanner_orchestrator = ScanOrchestrator(config)
    return scanner_orchestrator


def get_allowed_targets():
    return [
        "localhost",
        "127.0.0.1",
        "example.com",
        "staging.example.com",
        "test.example.com"
    ]


def is_target_allowed(target_url: str) -> bool:
    try:
        parsed_url = urlparse(target_url)
        target_host = parsed_url.netloc.lower()
        for allowed in get_allowed_targets():
            if target_host == allowed.lower() or target_host.endswith(f".{allowed.lower()}"):
                return True
        return False
    except Exception:
        return False


def _validated_override_value(key: str, value: Any) -> Any:
    if key in _LIST_OVERRIDE_KEYS:
        if not isinstance(value, (list, tuple)):
            raise ValueError(f"Scanner config '{key}' must be a list of strings")
        cleaned = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError(
                    f"Scanner config '{key}' must be a list of strings"
                )
            text = item.strip()
            if not text or len(text) > _MAX_OVERRIDE_ITEM_LENGTH:
                raise ValueError(f"Scanner config '{key}' has an invalid entry")
            if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
                raise ValueError(f"Scanner config '{key}' has an invalid entry")
            cleaned.append(text)
        if len(cleaned) > _MAX_OVERRIDE_LIST_ITEMS:
            raise ValueError(f"Scanner config '{key}' has too many entries")
        return cleaned
    if key in _INT_OVERRIDE_LIMITS:
        minimum, maximum = _INT_OVERRIDE_LIMITS[key]
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not minimum <= value <= maximum
        ):
            raise ValueError(
                f"Scanner config '{key}' must be an integer between "
                f"{minimum} and {maximum}"
            )
        return value
    if key == "dast_rate_limit":
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not 0.1 <= float(value) <= 50
        ):
            raise ValueError(
                "Scanner config 'dast_rate_limit' must be between 0.1 and 50"
            )
        return float(value)
    raise ValueError(f"Unsupported scanner config override: {key}")


def validate_scanner_config_overrides(updates: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Validate request-scoped tuning overrides without touching engine state."""
    if updates is None:
        return {}
    if not isinstance(updates, dict):
        raise ValueError("Scanner config must be an object")
    unknown = sorted(set(updates) - _SAFE_CONFIG_OVERRIDE_KEYS)
    if unknown:
        raise ValueError(
            "Unsupported scanner config override(s): " + ", ".join(unknown)
        )
    return {
        key: _validated_override_value(key, value)
        for key, value in updates.items()
    }


def update_scanner_config(config: ScanConfig, updates: Optional[Dict[str, Any]]):
    """Apply only validated, non-security-sensitive tuning keys."""
    for key, value in validate_scanner_config_overrides(updates).items():
        setattr(config, key, value)


def create_scanner_engine(
    *,
    target_url: Optional[str] = None,
    config_overrides: Optional[Dict[str, Any]] = None,
) -> ScanOrchestrator:
    """Build an isolated orchestrator copy for one background scan task."""
    base_engine = get_scanner_engine()
    if not isinstance(base_engine, ScanOrchestrator):
        # Preserve injected test doubles/custom orchestrator-compatible engines.
        return base_engine
    config = copy.deepcopy(base_engine.config)
    config.dast_target_allowlist = [target_url] if target_url else []
    config.enabled_scanners = []
    config.disabled_scanners = []
    config.lynis_host_audit = False
    update_scanner_config(config, config_overrides)
    return ScanOrchestrator(config)


def generate_findings_summary(findings: list) -> dict:
    active_findings = [f for f in findings if not getattr(f, 'suppressed', False)]

    summary = {
        'total_findings': len(findings),
        'active_findings': len(active_findings),
        'suppressed_findings': len(findings) - len(active_findings),
        'by_severity': {},
        'by_scanner': {},
        'by_scan_type': {},
    }

    for severity in ['critical', 'high', 'medium', 'low', 'info']:
        count = len([f for f in active_findings if getattr(f, 'severity', '') == severity])
        summary['by_severity'][severity] = count

    scanners = set(getattr(f, 'source', '') for f in active_findings)
    for scanner in scanners:
        count = len([f for f in active_findings if getattr(f, 'source', '') == scanner])
        summary['by_scanner'][scanner] = count

    scan_types = set(getattr(f, 'scan_type', '') for f in active_findings)
    for scan_type in scan_types:
        count = len([f for f in active_findings if getattr(f, 'scan_type', '') == scan_type])
        summary['by_scan_type'][scan_type] = count

    return summary
