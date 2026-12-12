"""PR security gate API endpoints."""
import asyncio
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from config import settings
from database import require_beanie
from models.gate import GateRequest, GateResponse, GateStatus
from models.user import User
from routes.dependencies import get_current_user
from services.gate import service as gate_service
from services.gate.sarif import build_sarif_document
from utils.rate_limit import limiter

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_beanie)])
_background_tasks: set[asyncio.Task] = set()


def _ensure_enabled() -> None:
    if not settings.gate_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Security gate is disabled",
        )


def _start_background(coro) -> None:
    """Keep a strong reference so the task is not garbage collected."""
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


@router.post(
    "/ci/gate",
    response_model=GateResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
@limiter.limit("10/minute")
async def create_gate_run(
    request: Request,
    response: Response,
    payload: GateRequest,
    current_user: User = Depends(get_current_user),
):
    _ensure_enabled()
    try:
        run, reused = await gate_service.create_or_reset_run(
            payload, str(current_user.id)
        )
    except gate_service.GateValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except gate_service.GatePermissionDenied as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing required project permission",
        ) from exc
    except gate_service.GateProjectNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found for repository",
        ) from exc

    response.status_code = (
        status.HTTP_200_OK if reused else status.HTTP_202_ACCEPTED
    )
    if not reused:
        _start_background(gate_service.execute_gate_run(run.gate_id))
    return run.to_response(reused=reused)


@router.get("/ci/gate/{gate_id}", response_model=GateResponse)
@limiter.limit("60/minute")
async def get_gate_run(
    request: Request,
    gate_id: str,
    current_user: User = Depends(get_current_user),
):
    _ensure_enabled()
    try:
        run = await gate_service.get_run_for_user(
            gate_id, str(current_user.id)
        )
    except gate_service.GateNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Gate run not found",
        ) from exc
    return run.to_response()


def _sarif_filename(gate_id: str) -> str:
    safe = "".join(
        char for char in gate_id if char.isalnum() or char in "-_"
    )
    return f"onyx-{safe or 'gate'}.sarif"


@router.get("/ci/gate/{gate_id}/sarif")
@limiter.limit("60/minute")
async def get_gate_sarif(
    request: Request,
    gate_id: str,
    current_user: User = Depends(get_current_user),
):
    _ensure_enabled()
    try:
        run = await gate_service.get_run_for_user(
            gate_id, str(current_user.id)
        )
    except gate_service.GateNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Gate run not found",
        ) from exc

    if run.status in (GateStatus.QUEUED, GateStatus.RUNNING):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Gate run is not complete",
        )

    content = json.dumps(
        build_sarif_document(run),
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return Response(
        content=content,
        media_type="application/sarif+json",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{_sarif_filename(run.gate_id)}"'
            )
        },
    )
