from utils.log_sanitization import sanitize_log_value


def test_sanitize_log_value_collapses_line_breaks():
    value = "alice\r\nINFO forged\nWARNING injected\rstill here"
    sanitized = sanitize_log_value(value)
    assert sanitized == "alice INFO forged WARNING injected still here"
    assert "\n" not in sanitized
    assert "\r" not in sanitized


def test_sanitize_log_value_caps_length():
    sanitized = sanitize_log_value("x" * 2000, limit=50)
    assert len(sanitized) == 50
