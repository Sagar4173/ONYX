"""Compatibility shim: canonical suppression engine lives in :mod:`onyx_cli.scanning.engine.suppression`."""
import sys

import onyx_cli.scanning.engine.suppression as _canonical

sys.modules[__name__] = _canonical
