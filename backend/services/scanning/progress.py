"""Monotonic, bounded scan progress state shared by the live scan UX.

The tracker never lowers the reported percentage within one scan, even when
concurrent scanners report events out of order or a stale duplicate arrives.
It also keeps a small, JSON-safe snapshot of per-scanner states so the scan
status API and websocket updates can explain what is happening without
unbounded data growth.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Mapping, Optional

MAX_TRACKED_SCANNERS = 64
MAX_MESSAGE_LENGTH = 500
MAX_SCANNER_MESSAGE_LENGTH = 300
MAX_SCANNER_NAME_LENGTH = 80

TERMINAL_PHASES = frozenset({"completed", "partial", "failed", "cancelled"})

_PHASE_RANK = {
    "initializing": 0,
    "cloning": 1,
    "scanning": 2,
    "finalizing": 3,
    "processing": 4,
    "completed": 5,
    "partial": 5,
    "failed": 5,
    "cancelled": 5,
}
_SCANNER_STATES = frozenset(
    {"pending", "running", "completed", "failed", "skipped"}
)
_SCANNER_STATE_RANK = {
    "pending": 0,
    "running": 1,
    "completed": 2,
    "failed": 2,
    "skipped": 2,
}
_SCANNER_STATE_BY_EVENT = {
    "tool_started": "running",
    "tool_completed": "completed",
    "tool_failed": "failed",
    "tool_skipped": "skipped",
}
_EVENT_PHASES = {
    "clone_started": "cloning",
    "clone_completed": "cloning",
    "scanner_plan": "scanning",
    "tool_started": "scanning",
    "tool_completed": "scanning",
    "tool_failed": "scanning",
    "tool_skipped": "scanning",
    "scan_finalizing": "finalizing",
    "processing": "processing",
    "saving_results": "processing",
}


def clamp_progress(value: Any, fallback: int = 0) -> int:
    """Return an integer percentage bounded to 0..100."""
    try:
        numeric = int(round(float(value)))
    except (TypeError, ValueError, OverflowError):
        try:
            numeric = int(fallback)
        except (TypeError, ValueError, OverflowError):
            numeric = 0
    return max(0, min(100, numeric))


def _optional_progress(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return max(0, min(100, int(round(float(value)))))
    except (TypeError, ValueError, OverflowError):
        return None


def _clean_text(value: Any, limit: int) -> str:
    if value is None:
        return ""
    try:
        text = str(value).strip()
    except Exception:
        text = ""
    return text[:limit]


def _clean_scanner_name(value: Any) -> str:
    return _clean_text(value, MAX_SCANNER_NAME_LENGTH)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class ScanProgressUpdate:
    progress: int
    phase: str
    message: str
    current_scanner: Optional[str]
    level: str
    changed: bool
    scan_state: Dict[str, Any]
    terminal: bool = False


class ScanProgressTracker:
    """Track one scan's monotonic progress and bounded scanner states."""

    def __init__(
        self,
        *,
        progress: int = 0,
        phase: str = "initializing",
        message: str = "",
        current_scanner: Optional[str] = None,
    ):
        self._progress = clamp_progress(progress)
        self._phase = phase if phase in _PHASE_RANK else "initializing"
        self._message = _clean_text(message, MAX_MESSAGE_LENGTH)
        self._current_scanner = (
            _clean_text(current_scanner, MAX_SCANNER_NAME_LENGTH + 40) or None
        )
        self._scanners: Dict[str, Dict[str, Any]] = {}
        self._updated_at = _now_iso()

    @property
    def progress(self) -> int:
        return self._progress

    @property
    def phase(self) -> str:
        return self._phase

    @property
    def is_terminal(self) -> bool:
        return self._phase in TERMINAL_PHASES

    def snapshot(self) -> Dict[str, Any]:
        """Return a JSON-safe snapshot suitable for storage and UI rendering."""
        scanners: List[Dict[str, Any]] = [
            dict(entry) for entry in self._scanners.values()
        ]
        counts = {
            "total": len(scanners),
            "pending": 0,
            "running": 0,
            "completed": 0,
            "failed": 0,
            "skipped": 0,
        }
        for scanner in scanners:
            state = scanner.get("state")
            if state in counts and state != "total":
                counts[state] += 1
        return {
            "version": 1,
            "phase": self._phase,
            "progress": self._progress,
            "message": self._message,
            "current_scanner": self._current_scanner,
            "scanners": scanners,
            "counts": counts,
            "updated_at": self._updated_at,
        }

    # ``scan_state`` is the wire name used by API and websocket payloads.
    @property
    def scan_state(self) -> Dict[str, Any]:
        return self.snapshot()

    def _signature(self) -> tuple:
        return (
            self._progress,
            self._phase,
            self._message,
            self._current_scanner,
            tuple(
                (
                    name,
                    entry.get("state"),
                    entry.get("message"),
                    entry.get("error"),
                    entry.get("findings"),
                    entry.get("stage"),
                )
                for name, entry in self._scanners.items()
            ),
        )

    def _make_update(
        self,
        *,
        before: tuple,
        level: str,
        force_changed: bool = False,
        terminal: bool = False,
    ) -> ScanProgressUpdate:
        changed = force_changed or self._signature() != before
        if changed:
            self._updated_at = _now_iso()
        return ScanProgressUpdate(
            progress=self._progress,
            phase=self._phase,
            message=self._message,
            current_scanner=self._current_scanner,
            level=level,
            changed=changed,
            scan_state=self.snapshot(),
            terminal=terminal or self.is_terminal,
        )

    def _advance_phase(self, phase: Optional[str]) -> None:
        if not phase or phase not in _PHASE_RANK:
            return
        if self._phase in TERMINAL_PHASES and phase not in TERMINAL_PHASES:
            return
        if phase in TERMINAL_PHASES:
            self._phase = phase
            return
        if _PHASE_RANK[phase] >= _PHASE_RANK[self._phase]:
            self._phase = phase

    def _bump_progress(self, value: Any) -> None:
        numeric = _optional_progress(value)
        if numeric is not None and numeric > self._progress:
            self._progress = numeric

    def _upsert_scanner(
        self,
        name: Any,
        state: Optional[str],
        *,
        message: Optional[str] = None,
        findings: Any = None,
        stage: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        clean_name = _clean_scanner_name(name)
        if not clean_name:
            return
        entry = self._scanners.get(clean_name)
        if entry is None:
            if len(self._scanners) >= MAX_TRACKED_SCANNERS:
                return
            entry = {"name": clean_name, "state": "pending"}
            self._scanners[clean_name] = entry
        current_state = entry.get("state", "pending")
        terminal_state = current_state in ("completed", "failed", "skipped")
        state_is_stale = state in _SCANNER_STATES and (
            _SCANNER_STATE_RANK[state]
            < _SCANNER_STATE_RANK.get(current_state, 0)
            or (terminal_state and state != current_state)
        )
        if state in _SCANNER_STATES and not state_is_stale:
            entry["state"] = state
        if message is not None and not state_is_stale:
            clean_message = _clean_text(message, MAX_SCANNER_MESSAGE_LENGTH)
            if clean_message:
                entry["message"] = clean_message
        if error is not None and not state_is_stale:
            clean_error = _clean_text(error, MAX_SCANNER_MESSAGE_LENGTH)
            if clean_error:
                entry["error"] = clean_error
        if findings is not None:
            try:
                count = max(0, int(findings))
            except (TypeError, ValueError):
                count = None
            if count is not None:
                entry["findings"] = count
        clean_stage = _clean_text(stage, 40)
        if clean_stage and not state_is_stale:
            entry["stage"] = clean_stage

    def set_checkpoint(
        self,
        progress: Any,
        phase: Optional[str],
        message: Optional[str] = None,
        *,
        current_scanner: Optional[str] = None,
        level: str = "INFO",
    ) -> ScanProgressUpdate:
        """Record an orchestrator checkpoint without moving progress back."""
        clean_level = _clean_text(level, 12).upper() or "INFO"
        if self.is_terminal:
            return self._make_update(
                before=self._signature(), level=clean_level
            )
        before = self._signature()
        self._bump_progress(progress)
        self._advance_phase(phase)
        clean_message = _clean_text(message, MAX_MESSAGE_LENGTH)
        if clean_message:
            self._message = clean_message
        current = _clean_text(
            current_scanner, MAX_SCANNER_NAME_LENGTH + 40
        ) or (clean_message[: MAX_SCANNER_NAME_LENGTH + 40] if clean_message else "")
        if current:
            self._current_scanner = current
        return self._make_update(before=before, level=clean_level)

    def apply_event(self, event: Mapping[str, Any]) -> ScanProgressUpdate:
        """Apply one scanner progress event with monotonic clamping."""
        if not isinstance(event, Mapping) or self.is_terminal:
            return self._make_update(
                before=self._signature(), level="SCAN"
            )
        before = self._signature()
        event_name = _clean_text(event.get("event") or "info", 60).lower()
        level = _clean_text(event.get("level") or "SCAN", 12).upper() or "SCAN"
        raw_message = _clean_text(
            event.get("message"), MAX_MESSAGE_LENGTH
        )
        raw_current = _clean_text(
            event.get("current_scanner"),
            MAX_SCANNER_NAME_LENGTH + 40,
        )
        stage = _clean_text(event.get("stage"), 40) or None
        tool = _clean_scanner_name(event.get("tool"))

        plan_phase = event.get("phase")
        phase = (
            plan_phase
            if isinstance(plan_phase, str) and plan_phase in _PHASE_RANK
            else _EVENT_PHASES.get(event_name)
        )

        if event_name == "scanner_plan":
            plan = event.get("scanners")
            if isinstance(plan, list):
                for item in plan[:MAX_TRACKED_SCANNERS]:
                    if not isinstance(item, Mapping):
                        continue
                    name = (
                        item.get("name")
                        or item.get("scanner")
                        or item.get("tool")
                    )
                    self._upsert_scanner(
                        name,
                        _clean_text(item.get("state"), 20) or "pending",
                        message=item.get("message"),
                        findings=item.get("findings"),
                        stage=item.get("stage") or stage,
                    )
        elif event_name in _SCANNER_STATE_BY_EVENT and tool:
            state = _SCANNER_STATE_BY_EVENT[event_name]
            failure = _clean_text(
                event.get("error"), MAX_SCANNER_MESSAGE_LENGTH
            )
            message = raw_message or failure or None
            self._upsert_scanner(
                tool,
                state,
                message=message,
                findings=event.get("findings")
                if event_name == "tool_completed"
                else None,
                stage=stage,
                error=failure if event_name == "tool_failed" else None,
            )

        self._advance_phase(phase)
        self._bump_progress(event.get("progress"))
        if raw_message:
            self._message = raw_message
        if raw_current:
            self._current_scanner = raw_current
        elif raw_message:
            self._current_scanner = raw_message[: MAX_SCANNER_NAME_LENGTH + 40]
        return self._make_update(before=before, level=level)

    def reconcile_result(self, scan_metadata: Any) -> ScanProgressUpdate:
        """Fill missing scanner outcomes from final scan metadata.

        Custom or older scanners may not emit per-tool progress events. The
        final metadata still lets the status UI show truthful completion,
        failure, and skip states instead of an empty scanner list.
        """
        if not isinstance(scan_metadata, Mapping) or self.is_terminal:
            return self._make_update(
                before=self._signature(), level="SCAN"
            )
        before = self._signature()
        tools_used = scan_metadata.get("tools_used")
        failed_tools = scan_metadata.get("failed_tools")
        selected = scan_metadata.get("selected_scanners")
        names: List[str] = []
        for value in (selected, tools_used, failed_tools):
            if isinstance(value, list):
                names.extend(
                    name
                    for name in value
                    if isinstance(name, str) and name.strip()
                )
        tools_used_set = (
            {str(name) for name in tools_used}
            if isinstance(tools_used, list)
            else set()
        )
        failed_tools_set = (
            {str(name) for name in failed_tools}
            if isinstance(failed_tools, list)
            else set()
        )
        for name in dict.fromkeys(names):
            clean_name = _clean_scanner_name(name)
            if not clean_name:
                continue
            existing = self._scanners.get(clean_name)
            if existing is not None and existing.get("state") not in (
                "pending",
                None,
            ):
                continue
            if clean_name in failed_tools_set:
                state = "failed"
                message = "Scanner did not complete"
            elif clean_name in tools_used_set:
                state = "completed"
                message = "Completed"
            else:
                state = "pending"
                message = "Not reported"
            self._upsert_scanner(
                clean_name, state, message=message
            )
        return self._make_update(before=before, level="SCAN")

    def finish(
        self,
        phase: str,
        *,
        progress: Any = None,
        message: Optional[str] = None,
        current_scanner: Optional[str] = None,
        level: Optional[str] = None,
    ) -> ScanProgressUpdate:
        """Mark the scan terminal while preserving progress for failures."""
        if phase not in TERMINAL_PHASES:
            raise ValueError(f"Unsupported terminal scan phase: {phase}")
        before = self._signature()
        if phase in ("completed", "partial"):
            self._bump_progress(100)
            self._progress = max(self._progress, 100)
        else:
            # Failure/cancellation keep the last observed progress so the UI
            # never jumps backward to 0% when a scan stops early.
            self._bump_progress(progress)
        for entry in self._scanners.values():
            current_state = entry.get("state")
            if current_state not in ("pending", "running"):
                continue
            if phase in ("completed", "partial"):
                entry["state"] = "skipped"
                entry["message"] = "No result reported"
            elif phase == "failed":
                if current_state == "running":
                    entry["state"] = "failed"
                    entry["message"] = "Did not finish before scan failed"
                else:
                    entry["state"] = "skipped"
                    entry["message"] = "Did not start before scan failed"
            else:
                entry["state"] = "skipped"
                entry["message"] = "Cancelled before completion"
        self._phase = phase
        clean_message = _clean_text(message, MAX_MESSAGE_LENGTH)
        if clean_message:
            self._message = clean_message
        clean_current = _clean_text(
            current_scanner, MAX_SCANNER_NAME_LENGTH + 40
        )
        self._current_scanner = clean_current or None
        clean_level = _clean_text(level, 12).upper()
        if not clean_level:
            clean_level = (
                "ERROR"
                if phase == "failed"
                else "WARN"
                if phase in ("partial", "cancelled")
                else "INFO"
            )
        return self._make_update(
            before=before,
            level=clean_level,
            force_changed=True,
            terminal=True,
        )


_PHASE_ALIASES = {
    "pending": "initializing",
    "queued": "initializing",
    "in_progress": "scanning",
    "cloning": "cloning",
    "initializing": "initializing",
    "scanning": "scanning",
    "finalizing": "finalizing",
    "processing": "processing",
    "completed": "completed",
    "partial": "partial",
    "failed": "failed",
    "cancelled": "cancelled",
    "canceled": "cancelled",
}


def _phase_from_progress(progress: int) -> str:
    if progress < 10:
        return "initializing"
    if progress < 20:
        return "cloning"
    if progress < 78:
        return "scanning"
    if progress < 100:
        return "processing"
    return "processing"


def build_scan_state(
    scan_state: Any = None,
    *,
    progress: Any = 0,
    status: Any = None,
    current_scanner: Any = None,
    message: Any = None,
    tools_used: Any = None,
    failed_tools: Any = None,
    selected_scanners: Any = None,
) -> Dict[str, Any]:
    """Return a complete, JSON-safe scan state for status payloads.

    Persisted state written by the tracker is preferred. Older reports (or a
    failed write) fall back to reconstructing scanner outcomes from report
    metadata so clients always receive the same shape.
    """
    status_text = _clean_text(
        getattr(status, "value", status), 30
    ).lower()
    report_progress = clamp_progress(progress)
    existing = scan_state if isinstance(scan_state, Mapping) else {}
    existing_progress = _optional_progress(existing.get("progress"))
    effective_progress = report_progress
    if existing_progress is not None:
        effective_progress = max(effective_progress, existing_progress)
    if status_text in ("completed", "partial"):
        effective_progress = 100

    existing_phase = _clean_text(existing.get("phase"), 30).lower()
    phase = _PHASE_ALIASES.get(existing_phase)
    if status_text in TERMINAL_PHASES:
        phase = status_text
    elif not phase:
        phase = _phase_from_progress(effective_progress)
    elif status_text in ("pending", "queued"):
        phase = "initializing"

    scanners: List[Dict[str, Any]] = []
    raw_scanners = existing.get("scanners")
    if isinstance(raw_scanners, list):
        for item in raw_scanners[:MAX_TRACKED_SCANNERS]:
            if not isinstance(item, Mapping):
                continue
            name = _clean_scanner_name(
                item.get("name") or item.get("scanner")
            )
            if not name:
                continue
            state = _clean_text(item.get("state"), 20).lower()
            if state not in _SCANNER_STATES:
                state = "pending"
            entry: Dict[str, Any] = {"name": name, "state": state}
            for key, limit in (
                ("message", MAX_SCANNER_MESSAGE_LENGTH),
                ("error", MAX_SCANNER_MESSAGE_LENGTH),
                ("stage", 40),
            ):
                value = _clean_text(item.get(key), limit)
                if value:
                    entry[key] = value
            try:
                findings = max(0, int(item.get("findings")))
            except (TypeError, ValueError):
                findings = None
            if findings is not None:
                entry["findings"] = findings
            scanners.append(entry)

    if not scanners:
        used = [
            _clean_scanner_name(name)
            for name in (tools_used if isinstance(tools_used, list) else [])
        ]
        failed = [
            _clean_scanner_name(name)
            for name in (failed_tools if isinstance(failed_tools, list) else [])
        ]
        selected = [
            _clean_scanner_name(name)
            for name in (
                selected_scanners
                if isinstance(selected_scanners, list)
                else []
            )
        ]
        used_set = {name for name in used if name}
        failed_set = {name for name in failed if name}
        for name in dict.fromkeys(
            [*selected, *used, *failed]
        ):
            if not name:
                continue
            if name in failed_set:
                entry = {
                    "name": name,
                    "state": "failed",
                    "message": "Scanner did not complete",
                }
            elif name in used_set:
                entry = {
                    "name": name,
                    "state": "completed",
                    "message": "Completed",
                }
            elif status_text in TERMINAL_PHASES:
                entry = {
                    "name": name,
                    "state": "skipped",
                    "message": "Did not run",
                }
            else:
                entry = {
                    "name": name,
                    "state": "pending",
                    "message": "Queued",
                }
            scanners.append(entry)

    if status_text in ("completed", "partial"):
        for entry in scanners:
            if entry.get("state") in ("pending", "running"):
                entry["state"] = "skipped"
                entry.setdefault("message", "No result reported")
    elif status_text == "cancelled":
        for entry in scanners:
            if entry.get("state") in ("pending", "running"):
                entry["state"] = "skipped"
                entry["message"] = "Cancelled before completion"
    elif status_text == "failed":
        for entry in scanners:
            if entry.get("state") == "running":
                entry["state"] = "failed"
                entry.setdefault("message", "Did not finish before scan failed")
            elif entry.get("state") == "pending":
                entry["state"] = "skipped"
                entry["message"] = "Did not start before scan failed"

    counts = {
        "total": len(scanners),
        "pending": 0,
        "running": 0,
        "completed": 0,
        "failed": 0,
        "skipped": 0,
    }
    for entry in scanners:
        state = entry.get("state")
        if state in counts and state != "total":
            counts[state] += 1

    clean_current = _clean_text(
        existing.get("current_scanner") or current_scanner,
        MAX_SCANNER_NAME_LENGTH + 40,
    ) or None
    if status_text in TERMINAL_PHASES:
        clean_current = None
    existing_message = _clean_text(
        existing.get("message"), MAX_MESSAGE_LENGTH
    )
    explicit_message = _clean_text(message, MAX_MESSAGE_LENGTH)
    if status_text in ("failed", "cancelled") and explicit_message:
        clean_message = explicit_message
    else:
        clean_message = existing_message or explicit_message
    if not clean_message and clean_current:
        clean_message = clean_current
    updated_at = _clean_text(existing.get("updated_at"), 80) or _now_iso()
    return {
        "version": 1,
        "phase": phase,
        "progress": effective_progress,
        "message": clean_message,
        "current_scanner": clean_current,
        "scanners": scanners,
        "counts": counts,
        "updated_at": updated_at,
    }
