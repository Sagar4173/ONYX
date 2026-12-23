"""Compatibility shim: canonical gate diff helpers live in :mod:`onyx_cli.gate_diff`."""
import sys

import onyx_cli.gate_diff as _canonical

sys.modules[__name__] = _canonical
