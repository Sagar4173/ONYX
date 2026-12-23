"""Compatibility shim: canonical scanner lives in :mod:`onyx_cli.scanning.scanners.safety_scanner`."""
import sys

import onyx_cli.scanning.scanners.safety_scanner as _canonical

sys.modules[__name__] = _canonical
