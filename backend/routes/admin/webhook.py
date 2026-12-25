"""
Admin webhook configuration endpoints.

Allows administrators to view the webhook integration status and rotate
the shared webhook secret for dotenv-managed deployments. Deployments that
inject WEBHOOK_SECRET through the process environment must rotate it host-side.
"""
import logging
import secrets
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request, status

import runtime_env
from config import settings
from models.user import User
from routes.dependencies import require_admin
from utils.log_sanitization import sanitize_log_value
from utils.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter()

ENV_PATH = Path(__file__).resolve().parents[2] / ".env"
SECRET_LINE_PREFIX = "WEBHOOK_SECRET="


def _load_env_lines() -> List[str]:
    if not ENV_PATH.exists():
        return []
    return ENV_PATH.read_text(encoding="utf-8").splitlines()


def _save_env_lines(lines: List[str]) -> None:
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _webhook_url(request: Request) -> str:
    base = str(request.base_url).rstrip("/")
    return f"{base}/api/webhook/"


@router.get("/webhook/status")
@limiter.limit("30/minute")
async def get_webhook_status(
    request: Request,
    current_user: User = Depends(require_admin),
) -> Dict[str, Any]:
    """Show webhook integration status. Never returns the full secret."""
    secret = settings.webhook_secret or ""
    return {
        "configured": bool(secret),
        "secret_prefix": secret[:8] if secret else None,
        "url": _webhook_url(request),
        "events": ["push", "pull_request"],
        "auth": ["x-onyx-webhook-secret", "x-hub-signature-256"],
    }


@router.post("/webhook/rotate")
@limiter.limit("5/hour")
async def rotate_webhook_secret(
    request: Request,
    current_user: User = Depends(require_admin),
) -> Dict[str, Any]:
    """Generate a new webhook secret and persist it to backend/.env.

    When WEBHOOK_SECRET is injected by the process environment (systemd,
    Docker Compose, Kubernetes), the environment wins over the dotenv file and
    this endpoint cannot rotate the effective secret. Detect that from the
    pre-dotenv snapshot: checking os.environ directly would also match values
    python-dotenv copied out of backend/.env. Any defined value, including an
    empty string, counts as environment-managed because it still shadows the
    dotenv file. Fail loudly instead of reporting a rotation that will not
    take effect.
    """
    if runtime_env.is_process_managed("WEBHOOK_SECRET"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "WEBHOOK_SECRET is managed by the deployment environment. "
                "Rotate it in the host environment file and restart the backend; "
                "this endpoint only supports dotenv-managed deployments."
            ),
        )

    new_secret = secrets.token_hex(32)

    lines = _load_env_lines()
    kept = [line for line in lines if not line.startswith(SECRET_LINE_PREFIX)]
    kept.append(f"{SECRET_LINE_PREFIX}{new_secret}")

    try:
        _save_env_lines(kept)
    except OSError as e:
        logger.error(f"Failed to persist webhook secret to {ENV_PATH}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not write the new secret to backend/.env (permission problem). "
                   "Rotate it manually or fix .env write access.",
        )

    logger.warning(f"Webhook secret rotated by {sanitize_log_value(current_user.email)}")

    return {
        "secret": new_secret,
        "url": _webhook_url(request),
        "restart_required": True,
        "message": "Webhook secret rotated. Restart the backend service to apply it, "
                   "then update your GitHub webhook with the new secret.",
    }
