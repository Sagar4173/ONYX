"""Compatibility shim: canonical hooks live in :mod:`onyx_cli.hooks`."""
import sys

import onyx_cli.hooks as _canonical

sys.modules[__name__] = _canonical
