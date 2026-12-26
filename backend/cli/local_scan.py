"""Compatibility shim: canonical local scan lives in :mod:`onyx_cli.scan`."""
from onyx_cli.scan import (
    DEFAULT_FAIL_ON,
    SEVERITIES,
    LocalScanError,
    LocalScanResult,
    git_changed_files,
    parse_fail_on,
    print_result,
    repository_root,
    run_local_scan,
    run_scan_command,
)
from onyx_cli.scan_result import EXIT_ERROR, EXIT_FAILED, EXIT_PASSED

__all__ = [
    "DEFAULT_FAIL_ON",
    "EXIT_ERROR",
    "EXIT_FAILED",
    "EXIT_PASSED",
    "SEVERITIES",
    "LocalScanError",
    "LocalScanResult",
    "git_changed_files",
    "parse_fail_on",
    "print_result",
    "repository_root",
    "run_local_scan",
    "run_scan_command",
]
