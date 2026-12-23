"""Compatibility shim: canonical exceptions live in :mod:`onyx_cli.scanning.base.exceptions`."""
import sys

import onyx_cli.scanning.base.exceptions as _canonical

sys.modules[__name__] = _canonical
