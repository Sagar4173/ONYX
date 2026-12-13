import logging
import re
from typing import TYPE_CHECKING, Any, Dict, Optional

if TYPE_CHECKING:
    from prometheus_fastapi_instrumentator import Instrumentator

logger = logging.getLogger(__name__)

_SENSITIVE_KEY_MARKERS = (
    "api_token",
    "access_token",
    "refresh_token",
    "password",
    "authorization",
    "api_key",
    "private_key",
    "secret",
    "cookie",
)
_JSON_SECRET = re.compile(
    r'(?i)("(?:api[_-]?token|access[_-]?token|refresh[_-]?token|password|'
    r'secret|api[_-]?key|authorization)"\s*:\s*)"(?:[^"\\]|\\.)*"'
)
_AUTH_SCHEME = re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}")


def _is_sensitive_key(key: Any) -> bool:
    normalized = str(key).lower().replace("-", "_")
    if normalized.endswith("token") or normalized in {"token", "cookies"}:
        return True
    return any(marker in normalized for marker in _SENSITIVE_KEY_MARKERS)


def _redact_text(value: str) -> str:
    value = _JSON_SECRET.sub(r'\1"[redacted]"', value)
    return _AUTH_SCHEME.sub(lambda match: f"{match.group(1)} [redacted]", value)


def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[redacted]" if _is_sensitive_key(key) else _scrub(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_scrub(item) for item in value)
    if isinstance(value, str):
        return _redact_text(value)
    return value


def scrub_sentry_event(
    event: Dict[str, Any],
    hint: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Remove credentials and request bodies before an event leaves the process."""
    request = event.get("request")
    if isinstance(request, dict):
        request.pop("data", None)
    return _scrub(event)


class MonitoringService:
    def __init__(self):
        self.sentry_initialized = False
        self.prometheus_instrumentor: Optional["Instrumentator"] = None

    def init_sentry(self, dsn: str, environment: str = "development"):
        if not dsn:
            logger.warning("No Sentry DSN configured -- skipping Sentry initialization")
            return

        import sentry_sdk

        sentry_sdk.init(
            dsn=dsn,
            environment=environment,
            traces_sample_rate=0.2,
            send_default_pii=False,
            attach_stacktrace=True,
            max_request_body_size="never",
            include_local_variables=False,
            before_send=scrub_sentry_event,
            before_send_transaction=scrub_sentry_event,
        )
        self.sentry_initialized = True
        logger.info("Sentry error tracking initialized")

    def init_prometheus(self, app):
        if not app:
            logger.warning("No FastAPI app provided -- skipping Prometheus initialization")
            return

        from prometheus_fastapi_instrumentator import Instrumentator

        self.prometheus_instrumentor = Instrumentator(
            should_group_status_codes=True,
            should_ignore_untemplated=True,
        )
        self.prometheus_instrumentor.instrument(app).expose(app, endpoint="/metrics")
        logger.info("Prometheus metrics exposed at /metrics")
