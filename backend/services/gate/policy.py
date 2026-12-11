"""Policy hashing and fail/pass/error evaluation for the PR gate."""
import hashlib
import json
from collections import Counter
from typing import Sequence, Tuple

from models.base import SeverityLevel
from models.gate import GateDecision, GateFinding, GatePolicy

_SEVERITY_ORDER = (
    SeverityLevel.CRITICAL,
    SeverityLevel.HIGH,
    SeverityLevel.MEDIUM,
    SeverityLevel.LOW,
    SeverityLevel.INFO,
)


def compute_policy_hash(policy: GatePolicy) -> str:
    """Return a stable hash of the security-relevant policy fields."""
    canonical = json.dumps(
        {
            "fail_on_new": sorted(severity.value for severity in policy.fail_on_new),
            "warn_on_new": sorted(severity.value for severity in policy.warn_on_new),
            "fail_on_scan_error": policy.fail_on_scan_error,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def evaluate_policy(
    new_findings: Sequence[GateFinding],
    scanner_errors: Sequence[str],
    policy: GatePolicy,
) -> Tuple[GateDecision, str]:
    """Evaluate a completed scan.

    Scan errors win over findings when the policy fails closed. A severity that
    appears in both lists fails, because ``fail_on_new`` is checked first.
    """
    if scanner_errors and policy.fail_on_scan_error:
        return (
            GateDecision.ERROR,
            f"Gate scan failed: {len(scanner_errors)} scanner error(s)",
        )

    failing_severities = set(policy.fail_on_new)
    failing = [
        finding for finding in new_findings
        if finding.severity in failing_severities
    ]
    if failing:
        counts = Counter(finding.severity.value for finding in failing)
        detail = ", ".join(
            f"{counts[severity.value]} {severity.value}"
            for severity in _SEVERITY_ORDER
            if counts.get(severity.value)
        )
        return GateDecision.FAIL, f"New blocking findings: {detail}"

    if new_findings:
        return (
            GateDecision.PASS,
            f"{len(new_findings)} new non-blocking finding(s)",
        )

    if scanner_errors:
        return (
            GateDecision.PASS,
            f"Scan completed with {len(scanner_errors)} scanner error(s)",
        )

    return GateDecision.PASS, "No new findings in changed files"
