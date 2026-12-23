"""Compatibility shim: canonical utilities live in :mod:`onyx_cli.datetime_utils`."""
import sys

import onyx_cli.datetime_utils as _canonical

sys.modules[__name__] = _canonical
