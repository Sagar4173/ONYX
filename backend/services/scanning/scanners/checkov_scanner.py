"""Compatibility shim: canonical scanner lives in :mod:`onyx_cli.scanning.scanners.checkov_scanner`."""
import sys

import onyx_cli.scanning.scanners.checkov_scanner as _canonical

sys.modules[__name__] = _canonical
