"""Compatibility shim: canonical models live in :mod:`onyx_cli.models`."""
import sys

import onyx_cli.models as _canonical

sys.modules[__name__] = _canonical
