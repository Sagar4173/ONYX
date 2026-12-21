"""Compatibility facade for the canonical :mod:`onyx_cli.cli` module."""
from onyx_cli import cli as _cli
from onyx_cli.cli import *  # noqa: F401,F403

def __getattr__(name):
    return getattr(_cli, name)


def _run_fix(args):
    _cli.load_backend_env()
    from cli.local_fix import run_fix_command

    return run_fix_command(args)


def _run_mcp(args):
    _cli.load_backend_env()
    from cli.mcp import run_mcp_command

    return run_mcp_command(args)


def main(argv=None):
    return _cli.main(argv, run_fix=_run_fix, run_mcp=_run_mcp)


if __name__ == "__main__":
    import sys

    sys.exit(main())
