"""Server gate adapter for the standalone ONYX scanner core.

The hosted gate reads timeout and Semgrep rule settings from server
configuration. Local CLI scans call :mod:`onyx_cli.gate_scanner` directly with
safe standalone defaults and never import server settings.
"""
from __future__ import annotations

import os  # Re-exported for callers that patch os.replace/path.

from config import settings
from onyx_cli.gate_scanner import (
    DEFAULT_GATE_SCAN_OPTIONS,
    GateScanOptions,
    GateScanOutcome,
    build_gate_scan_config as _build_gate_scan_config,
    build_gate_scanners as _build_gate_scanners,
    discard_scan_mirror,
    run_gate_scan as _run_gate_scan,
)

__all__ = [
    "DEFAULT_GATE_SCAN_OPTIONS",
    "GateScanOptions",
    "GateScanOutcome",
    "build_gate_scan_config",
    "build_gate_scanners",
    "discard_scan_mirror",
    "gate_scan_options_from_settings",
    "os",
    "run_gate_scan",
]

def gate_scan_options_from_settings() -> GateScanOptions:
    return GateScanOptions(
        timeout_seconds=settings.gate_scan_timeout_seconds,
        semgrep_rules=settings.gate_semgrep_rules,
    )


def build_gate_scan_config():
    return _build_gate_scan_config(gate_scan_options_from_settings())


def build_gate_scanners():
    return _build_gate_scanners(gate_scan_options_from_settings())


async def run_gate_scan(
    root,
    scanners=None,
    suppression_root=None,
    include_paths=None,
    options=None,
    scanner_targets=None,
    progress_callback=None,
    snapshot_files=None,
    snapshot_suppression=None,
):
    return await _run_gate_scan(
        root,
        scanners=scanners,
        suppression_root=suppression_root,
        include_paths=include_paths,
        options=options or gate_scan_options_from_settings(),
        scanner_targets=scanner_targets,
        progress_callback=progress_callback,
        snapshot_files=snapshot_files,
        snapshot_suppression=snapshot_suppression,
    )


__all__ = [
    "DEFAULT_GATE_SCAN_OPTIONS",
    "GateScanOptions",
    "GateScanOutcome",
    "build_gate_scan_config",
    "build_gate_scanners",
    "discard_scan_mirror",
    "gate_scan_options_from_settings",
    "run_gate_scan",
]
