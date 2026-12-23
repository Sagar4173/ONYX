"""Compatibility shim: canonical models live in :mod:`onyx_cli.scanning.base.models`."""
import sys

import onyx_cli.scanning.base.models as _canonical

sys.modules[__name__] = _canonical
