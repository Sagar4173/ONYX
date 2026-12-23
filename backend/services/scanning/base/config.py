"""Compatibility shim: canonical config lives in :mod:`onyx_cli.scanning.base.config`."""
import sys

import onyx_cli.scanning.base.config as _canonical

sys.modules[__name__] = _canonical
