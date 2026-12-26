"""Bounded persistence helpers for scan findings.

MongoDB caps every document and update command at 16 MiB. Large scans can
produce thousands of findings (and previously persisted the full raw findings
twice), which made the report save fail with "update command document too
large". These helpers keep the findings payload comfortably below that limit
while preserving the report and scanner APIs.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence, Tuple

try:
    from bson import BSON
except Exception:  # pragma: no cover - bson ships with the backend
    BSON = None

# Leave several MiB of headroom below MongoDB's 16 MiB BSON limit for the rest
# of the report document (AI analysis, pending fixes, compliance data, ...).
MAX_FINDINGS_PAYLOAD_BYTES = 10 * 1024 * 1024

_FIX_METADATA_KEYS = ("package_name", "vulnerable_spec", "cve_id")
_HEAVY_FINDING_METADATA_KEYS = ("code_context", "pending_fix")
_SEVERITY_RANK = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1,
    "info": 0,
}


@dataclass(frozen=True)
class StoredScanFindings:
    """Persisted findings payload that is guaranteed to fit the BSON budget."""

    scan_results: List[Dict[str, Any]]
    fix_metadata: List[Dict[str, Any]]
    truncated: bool
    stored_findings: int
    total_findings: int
    payload_bytes: int


def _value(value: Any) -> Any:
    return getattr(value, "value", value)


def _bson_size(value: Any) -> int:
    if BSON is not None:
        try:
            return len(BSON.encode({"v": value}))
        except Exception:
            # Best-effort operation; a recoverable failure must not mask the primary result.
            _ = None
    try:
        return len(json.dumps(value, default=str).encode("utf-8"))
    except Exception:
        return 0


def _payload_size(
    scan_results: Sequence[Dict[str, Any]],
    fix_metadata: Sequence[Dict[str, Any]],
) -> int:
    payload = {
        "scan_results": list(scan_results),
        "metadata": {"findings": list(fix_metadata)},
    }
    if BSON is not None:
        try:
            return len(BSON.encode(payload))
        except Exception:
            # Best-effort operation; a recoverable failure must not mask the primary result.
            _ = None
    return _bson_size(payload)


def _result_findings(result: Any) -> List[Any]:
    if isinstance(result, dict):
        findings = result.get("findings")
    else:
        findings = getattr(result, "findings", None)
    return list(findings) if isinstance(findings, (list, tuple)) else []


def _result_shell(result: Any) -> Dict[str, Any]:
    if isinstance(result, dict):
        data = {key: value for key, value in result.items() if key != "findings"}
        if "scanner" in data:
            data["scanner"] = _value(data["scanner"])
        if "status" in data:
            data["status"] = _value(data["status"])
        return data

    data = result.model_dump(
        mode="python",
        exclude={"findings"},
        exclude_none=True,
        exclude_defaults=True,
    )
    data["scanner"] = _value(result.scanner)
    data["status"] = _value(result.status)
    for key in ("started_at", "completed_at", "duration_seconds", "summary"):
        value = getattr(result, key, None)
        if value not in (None, "", {}):
            data[key] = value
    error_message = getattr(result, "error_message", None)
    if error_message:
        data["error_message"] = error_message
    return data


def _finding_dict(finding: Any, *, include_code_context: bool) -> Dict[str, Any]:
    if isinstance(finding, dict):
        data = dict(finding)
        metadata = data.get("metadata")
        metadata = dict(metadata) if isinstance(metadata, dict) else {}
        for key in ("scanner", "severity", "confidence"):
            if key in data:
                data[key] = _value(data[key])
    else:
        data = finding.model_dump(
            mode="python",
            exclude_none=True,
            exclude_defaults=True,
        )
        metadata = getattr(finding, "metadata", None)
        metadata = dict(metadata) if isinstance(metadata, dict) else {}
        if "scanner" in data:
            data["scanner"] = _value(data["scanner"])
        if "severity" in data:
            data["severity"] = _value(data["severity"])

    clean_metadata: Dict[str, Any] = {}
    for key, value in metadata.items():
        if key in _HEAVY_FINDING_METADATA_KEYS:
            continue
        clean_metadata[key] = value
    if include_code_context and isinstance(metadata.get("code_context"), dict):
        clean_metadata["code_context"] = metadata["code_context"]
    if clean_metadata:
        data["metadata"] = clean_metadata
    else:
        data.pop("metadata", None)
    return data


def _severity_of(finding: Any) -> str:
    severity = getattr(finding, "severity", None)
    if severity is None and isinstance(finding, dict):
        severity = finding.get("severity")
    return str(_value(severity) or "").lower()


def _fix_entry(finding_data: Dict[str, Any]) -> Dict[str, Any]:
    """Return the compact metadata.findings entry used by the fix runner."""
    entry: Dict[str, Any] = {}
    rule_id = finding_data.get("rule_id")
    if rule_id not in (None, ""):
        entry["rule_id"] = str(rule_id)
    finding_id = finding_data.get("id")
    if finding_id not in (None, "") and str(finding_id) != str(rule_id or ""):
        entry["id"] = str(finding_id)
    file_path = finding_data.get("file_path")
    if file_path not in (None, ""):
        entry["file_path"] = str(file_path)
    scanner = _value(finding_data.get("scanner"))
    if scanner not in (None, ""):
        entry["scanner"] = str(scanner)
    metadata = finding_data.get("metadata")
    if isinstance(metadata, dict):
        for key in _FIX_METADATA_KEYS:
            value = metadata.get(key)
            if value not in (None, "") and key not in entry:
                entry[key] = value
    for key in _FIX_METADATA_KEYS:
        value = finding_data.get(key)
        if value not in (None, "") and key not in entry:
            entry[key] = value
    return entry


def _fix_entries_for_results(
    results: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    return [
        _fix_entry(finding)
        for result in results
        for finding in (result.get("findings") or [])
        if isinstance(finding, dict)
    ]


def _assemble_results(
    entries: Sequence[Tuple[Dict[str, Any], List[Any]]],
    kept: Sequence[Tuple[int, int, Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    grouped: Dict[int, List[Tuple[int, Dict[str, Any]]]] = {}
    for result_index, finding_index, data in kept:
        grouped.setdefault(result_index, []).append((finding_index, data))
    results: List[Dict[str, Any]] = []
    for result_index, (shell, _) in enumerate(entries):
        selected = sorted(
            grouped.get(result_index, []), key=lambda item: item[0]
        )
        item = dict(shell)
        item["findings"] = [data for _, data in selected]
        results.append(item)
    return results


def prepare_scan_results_for_storage(
    scan_results: Sequence[Any],
    *,
    max_bytes: int = MAX_FINDINGS_PAYLOAD_BYTES,
) -> StoredScanFindings:
    """Serialize scan results within a bounded BSON payload budget.

    Preference order when the full payload is too large:
    1. keep everything including captured code context;
    2. keep findings but drop heavy code contexts from lowest severity first;
    3. keep the highest-severity findings that fit and mark the rest truncated.
    """
    entries: List[Tuple[Dict[str, Any], List[Any]]] = []
    for result in scan_results:
        entries.append((_result_shell(result), _result_findings(result)))
    total_findings = sum(len(findings) for _, findings in entries)

    if total_findings == 0:
        results_payload = [
            {**shell, "findings": []} for shell, _ in entries
        ]
        fix_payload: List[Dict[str, Any]] = []
        size = _payload_size(results_payload, fix_payload)
        return StoredScanFindings(
            scan_results=results_payload,
            fix_metadata=fix_payload,
            truncated=False,
            stored_findings=0,
            total_findings=total_findings,
            payload_bytes=size,
        )

    # 1. Try the complete payload with captured code context.
    all_kept: List[Tuple[int, int, Dict[str, Any]]] = []
    for result_index, (_, findings) in enumerate(entries):
        for finding_index, finding in enumerate(findings):
            all_kept.append(
                (
                    result_index,
                    finding_index,
                    _finding_dict(finding, include_code_context=True),
                )
            )
    full_results = _assemble_results(entries, all_kept)
    full_fix = _fix_entries_for_results(full_results)
    full_size = _payload_size(full_results, full_fix)
    if full_size <= max_bytes:
        return StoredScanFindings(
            scan_results=full_results,
            fix_metadata=full_fix,
            truncated=False,
            stored_findings=total_findings,
            total_findings=total_findings,
            payload_bytes=full_size,
        )

    # 2. Drop code context from every finding; this is usually enough because
    #    code excerpts dominate the payload for large code-scan result sets.
    no_context_kept: List[Tuple[int, int, Dict[str, Any]]] = []
    for result_index, (_, findings) in enumerate(entries):
        for finding_index, finding in enumerate(findings):
            no_context_kept.append(
                (
                    result_index,
                    finding_index,
                    _finding_dict(finding, include_code_context=False),
                )
            )
    no_context_results = _assemble_results(entries, no_context_kept)
    no_context_fix = _fix_entries_for_results(no_context_results)
    no_context_size = _payload_size(no_context_results, no_context_fix)
    if no_context_size <= max_bytes:
        # Re-add context to the highest-severity findings while budget allows.
        candidates: List[Tuple[int, int, int, Any, int]] = []
        order = 0
        for result_index, (_, findings) in enumerate(entries):
            for finding_index, finding in enumerate(findings):
                metadata = getattr(finding, "metadata", None)
                if isinstance(finding, dict):
                    metadata = finding.get("metadata")
                if not isinstance(metadata, dict):
                    order += 1
                    continue
                context = metadata.get("code_context")
                if isinstance(context, dict):
                    rank = _SEVERITY_RANK.get(_severity_of(finding), 1)
                    candidates.append(
                        (rank, order, result_index, finding_index, context)
                    )
                order += 1
        candidates.sort(key=lambda item: (-item[0], item[1]))
        remaining = max_bytes - no_context_size
        selected_contexts = set()
        for _, _, result_index, finding_index, context in candidates:
            cost = _bson_size(context) + 32
            if cost <= remaining:
                remaining -= cost
                selected_contexts.add((result_index, finding_index))
        if selected_contexts:
            selective_kept: List[Tuple[int, int, Dict[str, Any]]] = []
            for result_index, (_, findings) in enumerate(entries):
                for finding_index, finding in enumerate(findings):
                    selective_kept.append(
                        (
                            result_index,
                            finding_index,
                            _finding_dict(
                                finding,
                                include_code_context=(
                                    (result_index, finding_index)
                                    in selected_contexts
                                ),
                            ),
                        )
                    )
            selective_results = _assemble_results(entries, selective_kept)
            selective_fix = _fix_entries_for_results(selective_results)
            selective_size = _payload_size(selective_results, selective_fix)
            if selective_size <= max_bytes:
                return StoredScanFindings(
                    scan_results=selective_results,
                    fix_metadata=selective_fix,
                    truncated=False,
                    stored_findings=total_findings,
                    total_findings=total_findings,
                    payload_bytes=selective_size,
                )
        return StoredScanFindings(
            scan_results=no_context_results,
            fix_metadata=no_context_fix,
            truncated=False,
            stored_findings=total_findings,
            total_findings=total_findings,
            payload_bytes=no_context_size,
        )

    # 3. Still too large: keep the highest-severity findings that fit and
    #    explicitly mark the persisted report as truncated.
    empty_results = [
        {**shell, "findings": []} for shell, _ in entries
    ]
    base_size = _payload_size(empty_results, [])
    budget = max(0, max_bytes - base_size)
    ranked: List[Tuple[int, int, int, int, Dict[str, Any], int]] = []
    order = 0
    for result_index, (_, findings) in enumerate(entries):
        for finding_index, finding in enumerate(findings):
            data = _finding_dict(finding, include_code_context=False)
            fix_entry = _fix_entry(data)
            cost = _bson_size(data) + _bson_size(fix_entry)
            rank = _SEVERITY_RANK.get(_severity_of(finding), 1)
            ranked.append(
                (rank, order, result_index, finding_index, data, cost)
            )
            order += 1
    ranked.sort(key=lambda item: (-item[0], item[1]))

    kept: List[Tuple[int, int, Dict[str, Any]]] = []
    remaining = budget
    for _, _, result_index, finding_index, data, cost in ranked:
        if cost > remaining:
            continue
        remaining -= cost
        kept.append((result_index, finding_index, data))

    results_payload = _assemble_results(entries, kept)
    fix_payload = _fix_entries_for_results(results_payload)
    size = _payload_size(results_payload, fix_payload)
    # Estimated per-finding costs can be a few bytes off due to array
    # overhead; shave the lowest-priority kept findings until it fits exactly.
    while kept and size > max_bytes:
        drop_count = max(1, len(kept) // 20)
        kept = kept[:-drop_count]
        results_payload = _assemble_results(entries, kept)
        fix_payload = _fix_entries_for_results(results_payload)
        size = _payload_size(results_payload, fix_payload)

    stored_count = len(kept)
    return StoredScanFindings(
        scan_results=results_payload,
        fix_metadata=fix_payload,
        truncated=stored_count < total_findings,
        stored_findings=stored_count,
        total_findings=total_findings,
        payload_bytes=size,
    )
