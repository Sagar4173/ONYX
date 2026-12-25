import subprocess
import sys
from pathlib import Path

from services.scanning.scanners.real_scanner import RealSecurityScanner

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_redact_code_snippet_handles_quotes_and_escapes():
    assert (
        RealSecurityScanner._redact_code_snippet("password = \"secret123\"")
        == "password = \"[REDACTED]\""
    )
    assert (
        RealSecurityScanner._redact_code_snippet("token = 'abc\\'def'")
        == "token = '[REDACTED]'"
    )
    assert (
        RealSecurityScanner._redact_code_snippet("api_key=plainvalue")
        == "api_key=[REDACTED]"
    )


def test_redact_code_snippet_handles_pathological_escapes_linearly():
    script = (
        "from services.scanning.scanners.real_scanner import RealSecurityScanner\n"
        "value = '\"' + '\\\\a' * 10000\n"
        "print(len(RealSecurityScanner._redact_code_snippet(value)))\n"
    )
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND_ROOT,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
