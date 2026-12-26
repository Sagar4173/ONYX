from tests.secret_fixtures import synthetic
from services.infrastructure.monitoring import (
    MonitoringService,
    scrub_sentry_event,
)


def test_scrubs_request_bodies_and_header_values():
    event = {
        "request": {
            "data": {"api_token": synthetic('super', '-secr', 'et-to', 'ken'), "email": "a@example.com"},
            "headers": {
                "Authorization": "Basic dXNlcjpwYXNz",
                "Accept": "application/json",
            },
        },
        "tags": {"environment": "test"},
    }

    scrubbed = scrub_sentry_event(event)

    assert "super-secret-token" not in str(scrubbed)
    assert "dXNlcjpwYXNz" not in str(scrubbed)
    assert scrubbed["request"].get("data") is None
    assert scrubbed["request"]["headers"]["Authorization"] == "[redacted]"
    assert scrubbed["request"]["headers"]["Accept"] == "application/json"
    assert scrubbed["tags"]["environment"] == "test"


def test_scrubs_values_in_stack_frame_variables():
    event = {
        "exception": {
            "values": [
                {
                    "stacktrace": {
                        "frames": [
                            {
                                "vars": {
                                    "api_token": synthetic('super', '-secr', 'et-to', 'ken'),
                                    "count": 3,
                                }
                            }
                        ]
                    }
                }
            ]
        }
    }

    scrubbed = scrub_sentry_event(event)

    variables = scrubbed["exception"]["values"][0]["stacktrace"]["frames"][0][
        "vars"
    ]
    assert variables["api_token"] == "[redacted]"
    assert variables["count"] == 3
    assert "super-secret-token" not in str(scrubbed)


def test_scrubs_embedded_json_and_authorization_strings():
    event = {
        "extra": {
            "body": '{"api_token": "super-secret-token", "email": "a@example.com"}',
            "header": "Authorization: Bearer abcdefghijklmnop",
        }
    }

    scrubbed = scrub_sentry_event(event)

    assert "super-secret-token" not in str(scrubbed)
    assert "abcdefghijklmnop" not in str(scrubbed)
    assert "a@example.com" in scrubbed["extra"]["body"]


def test_sentry_is_configured_without_request_bodies_or_local_variables(monkeypatch):
    import sentry_sdk

    captured = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **kwargs: captured.update(kwargs))

    MonitoringService().init_sentry("https://key@sentry.example/1")

    assert captured["max_request_body_size"] == "never"
    assert captured["include_local_variables"] is False
    assert captured["before_send"] is scrub_sentry_event
    assert captured["before_send_transaction"] is scrub_sentry_event


def test_init_sentry_accepts_the_options_with_the_installed_sdk():
    import sentry_sdk

    service = MonitoringService()
    try:
        service.init_sentry("https://public@example.invalid/1", environment="test")

        assert service.sentry_initialized is True
        client = sentry_sdk.get_client()
        assert client.options["max_request_body_size"] == "never"
        assert client.options["include_local_variables"] is False
        assert client.options["before_send"] is scrub_sentry_event
        assert client.options["before_send_transaction"] is scrub_sentry_event
        assert client.options["send_default_pii"] is False
    finally:
        sentry_sdk.get_client().close()
        sentry_sdk.init(dsn=None)
