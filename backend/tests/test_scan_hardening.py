from onyx_cli.models import ScannerType
from onyx_cli.scan import LocalScanResult
from onyx_cli.scanning.base.models import _source_scanner
from onyx_cli.scanning.scanners.diagnostics import _SAFETY_DEPRECATION_PATTERNS
from utils.scan_scoring import _number


def test_local_scan_result_lives_in_shared_module():
    from onyx_cli.scan_result import LocalScanResult as SharedLocalScanResult

    assert LocalScanResult is SharedLocalScanResult


def test_source_scanner_resolves_all_scanner_values_and_names():
    for member in ScannerType.__members__.values():
        assert _source_scanner(member.value, None) is member
        assert _source_scanner(member.name, None) is member


def test_number_rejects_non_finite_values():
    assert _number("nan") == 0.0
    assert _number("inf") == 0.0
    assert _number("-inf") == 0.0
    assert _number("12.5") == 12.5


def test_safety_deprecation_pattern_still_matches():
    assert any(
        pattern.match("+==================+")
        for pattern in _SAFETY_DEPRECATION_PATTERNS
    )
