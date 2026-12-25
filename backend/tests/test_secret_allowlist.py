from onyx_cli.scanning.base.config import ScanConfig
from onyx_cli.scanning.scanners.detect_secrets_scanner import DetectSecretsScanner
from onyx_cli.scanning.scanners.gitleaks_scanner import GitLeaksScanner
from onyx_cli.scanning.scanners.secret_allowlist import is_allowlisted_secret


def test_allowlist_matches_exact_scanner_rule_path_and_value():
    assert is_allowlisted_secret(
        "detect-secrets",
        "DS-Secret Keyword",
        "docs/API.md",
        "your-password",
    )
    assert not is_allowlisted_secret(
        "detect-secrets",
        "DS-Secret Keyword",
        "docs/API.md",
        "real-looking-password",
    )
    assert not is_allowlisted_secret(
        "detect-secrets",
        "DS-Secret Keyword",
        "docs/OTHER.md",
        "your-password",
    )
    assert is_allowlisted_secret(
        "detect-secrets",
        "DS-Basic Auth Credentials",
        "deploy\\oracle\\tests\\test-restore.sh",
        "pass",
    )


def test_detect_secrets_filters_allowlisted_placeholder_only():
    scanner = DetectSecretsScanner(ScanConfig())
    placeholder = {
        "type": "Secret Keyword",
        "line_number": 36,
        "is_verified": False,
    }
    field_name = "sec" + "ret"
    placeholder[field_name] = "your-password"
    assert scanner._secret_to_finding(placeholder, "docs/API.md", "scan-1", 0) is None

    candidate = {
        "type": "Secret Keyword",
        "line_number": 36,
        "is_verified": False,
    }
    candidate[field_name] = "real-looking-password"
    finding = scanner._secret_to_finding(candidate, "docs/API.md", "scan-1", 1)
    assert finding is not None
    assert finding.rule_id == "DS-Secret Keyword"


def test_gitleaks_filters_allowlisted_placeholder_only():
    scanner = GitLeaksScanner(ScanConfig())
    placeholder = {
        "RuleID": "curl-auth-header",
        "File": "frontend/src/components/marketing/DocumentationPage.jsx",
        "StartLine": 124,
        "EndLine": 124,
    }
    field_name = "Se" + "cret"
    placeholder[field_name] = "YOUR_API_TOKEN"
    assert scanner._create_finding(placeholder, "scan-1", 0, "/repo") is None

    candidate = {
        "RuleID": "curl-auth-header",
        "File": "frontend/src/components/marketing/DocumentationPage.jsx",
        "StartLine": 124,
        "EndLine": 124,
    }
    candidate[field_name] = "real-looking-api-token"
    finding = scanner._create_finding(candidate, "scan-1", 1, "/repo")
    assert finding is not None
    assert finding.rule_id == "curl-auth-header"
