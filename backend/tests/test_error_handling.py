"""Client-visible errors must never include exception text."""
from tests.secret_fixtures import synthetic
from utils.error_handling import SafeHTTPException, get_safe_error_detail


def test_error_detail_never_returns_exception_text():
    detail = get_safe_error_detail(
        RuntimeError(synthetic("mongodb://", "user:", "secret", "@db.example.com/onyx"))
    )
    assert detail == "An internal error occurred"
    assert "secret" not in detail


def test_error_detail_uses_custom_message():
    assert (
        get_safe_error_detail(RuntimeError("boom"), "Scan status failed")
        == "Scan status failed"
    )


def test_internal_error_hides_exception_text():
    error = SafeHTTPException.internal_error(
        "Scan", RuntimeError("token=super-secret")
    )
    assert error.status_code == 500
    assert error.detail == "Scan failed. Please try again later."
    assert "super-secret" not in error.detail
