"""Scanner selection for production scans and deterministic E2E runs."""

from config import settings

from .mock_scanner import MockSecurityScanner
from .real_scanner import RealSecurityScanner


def get_security_scanner():
    """Return the scanner for the current environment.

    ``USE_MOCK_SCANNERS`` exists for isolated E2E/CI databases. Refuse to use it
    in production so a misconfigured deployment cannot silently skip scans.
    """
    if not settings.use_mock_scanners:
        return RealSecurityScanner()

    if settings.environment.lower() == "production":
        raise RuntimeError(
            "USE_MOCK_SCANNERS must not be enabled in production"
        )

    return MockSecurityScanner()
