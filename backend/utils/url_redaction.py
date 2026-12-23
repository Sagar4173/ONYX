"""Compatibility shim: canonical utilities live in :mod:`onyx_cli.url_redaction`."""
import sys

import onyx_cli.url_redaction as _canonical

sys.modules[__name__] = _canonical
