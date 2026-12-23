"""Compatibility shim: canonical utilities live in :mod:`onyx_cli.scrub`."""
import sys

import onyx_cli.scrub as _canonical

sys.modules[__name__] = _canonical
