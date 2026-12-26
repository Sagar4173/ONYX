"""Human-readable rendering for local ONYX scan results."""
from __future__ import annotations

from typing import List

from onyx_cli.scan_result import LocalScanResult
from onyx_cli.terminal import safe_text, style, wrap_line

_STATUS_TEXT = {"passed": "PASS", "failed": "FAIL", "error": "ERROR"}
_STATUS_COLOR = {"passed": "green", "failed": "red", "error": "red"}


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    return f"{count} {singular if count == 1 else (plural or singular + 's')}"


def _info(label: str, value: str, width: int) -> List[str]:
    prefix = f"  {label.ljust(10)}"
    return wrap_line(prefix, safe_text(value, limit=1000), width)


def _summary(result: "LocalScanResult") -> str:
    fail_on = set(result.fail_on)
    blocking = sum(1 for item in result.findings if item.get("severity") in fail_on)
    other = len(result.findings) - blocking
    if result.status == "error":
        return "Scan incomplete; results cannot be treated as complete."
    if result.status == "failed":
        summary = _plural(blocking, "blocking finding")
        if other:
            summary += f", {_plural(other, 'other finding')}"
        return summary
    if result.scanner_errors:
        return "Policy passed with scanner errors; coverage is incomplete."
    if result.changed_files == 0:
        return "No changed paths to scan."
    if result.scanners_skipped:
        return "No blocking findings in the covered scope."
    if other:
        return f"No blocking findings; {_plural(other, 'other finding')} below threshold."
    return "No blocking findings"


def format_scan_result(
    result: "LocalScanResult",
    *,
    color: bool = False,
    width: int = 80,
) -> str:
    """Render a stable, linear, terminal-friendly scan result."""
    width = max(32, width)
    status = result.status if result.status in _STATUS_TEXT else "error"
    status_label = style(
        _STATUS_TEXT[status].ljust(5),
        _STATUS_COLOR[status],
        color=color,
    )
    lines: List[str] = ["onyx scan", ""]
    lines.extend(wrap_line(f"  {status_label}  ", _summary(result), width))

    scope = "working tree"
    if result.changed_files is not None:
        if result.base:
            scope = f"{_plural(result.changed_files, 'changed file')} since {result.base}"
        elif result.staged:
            scope = f"{_plural(result.changed_files, 'staged path')} (working-tree contents)"
        else:
            scope = _plural(result.changed_files, "changed file")
    policy = (
        f"fail on {', '.join(result.fail_on)}"
        if result.fail_on
        else "fail on none (report only)"
    )
    scanners = ", ".join(result.scanners_used) if result.scanners_used else "none"
    lines.append("")
    lines.extend(_info("Path", result.root, width))
    lines.extend(_info("Scope", scope, width))
    lines.extend(_info("Profile", result.profile, width))
    lines.extend(_info("Mode", getattr(result, "scan_mode", "repository"), width))
    lines.extend(_info("Scanners", scanners, width))
    if result.scanners_skipped:
        for index, name in enumerate(result.scanners_skipped):
            reason = (getattr(result, "skip_reasons", {}) or {}).get(name)
            value = f"{name} ({reason})" if reason else name
            lines.extend(_info("Skipped" if index == 0 else "", value, width))
    lines.extend(_info("Policy", policy, width))
    lines.extend(_info("Duration", f"{result.duration_seconds:.2f}s", width))

    if result.findings:
        lines.append("")
        lines.append(f"Findings ({len(result.findings)})")
        for finding in result.findings:
            severity = safe_text(finding.get("severity") or "unknown", limit=20).upper()
            location = safe_text(finding.get("file") or "unknown location", limit=500)
            if finding.get("line"):
                location += f":{safe_text(finding.get('line'), limit=20)}"
            rule = safe_text(finding.get("rule_id") or "", limit=120)
            title = safe_text(finding.get("title") or "", limit=300)
            body = location
            if rule:
                body += f"  {rule}"
            if title:
                body += f"  {title}"
            prefix = f"  {severity.ljust(8)}  "
            lines.extend(wrap_line(prefix, body, width))
    elif result.changed_files == 0 and not result.scanner_errors:
        lines.extend(["", "  No changed paths to scan."])
    elif status == "passed" and result.scanners_used and not result.scanner_errors:
        lines.append("")
        lines.append("  No findings in the scanned scope.")

    if result.scanner_errors:
        lines.append("")
        lines.append(f"Scanner errors ({len(result.scanner_errors)})")
        for error in result.scanner_errors:
            lines.extend(wrap_line("  ", safe_text(error, limit=1000), width))

    if result.scanners_skipped or result.scanner_errors:
        lines.append("")
        lines.extend(_info("Next", "onyx doctor", width))
    return "\n".join(lines)
