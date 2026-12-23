"""Compatibility shim: canonical scanner lives in :mod:`onyx_cli.scanning.scanners.ai_app_scanner`."""
import sys

import onyx_cli.scanning.scanners.ai_app_scanner as _canonical

sys.modules[__name__] = _canonical
