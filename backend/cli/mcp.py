"""Compatibility shim: canonical MCP server lives in :mod:`onyx_cli.mcp`."""
from onyx_cli.mcp import *  # noqa: F401,F403
from onyx_cli import mcp as _mcp


def _load_fix():
    from cli.local_fix import LocalFixError, run_local_fix

    return run_local_fix, LocalFixError


def run_mcp_command(args):
    return _mcp.run_mcp_command(args, local_fix=_load_fix)
