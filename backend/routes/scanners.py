import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter

from services.scanning import scanner_catalog

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Scanners"])


async def _check_scanner_availability(scanner_name: str, command: List[str]) -> Dict[str, Any]:
    """Check if a scanner is available and get its version."""
    return await scanner_catalog.check_command_availability(scanner_name, command)


@router.get("/scanners/health")
async def get_scanners_health():
    """Get truthful health status for every canonical scanner."""
    try:
        results = await scanner_catalog.collect_scanner_health(
            check_versions=True
        )
    except Exception as exc:
        logger.warning(
            "Scanner health collection failed (%s)", type(exc).__name__
        )
        results = scanner_catalog.error_scanner_health()
    summary = scanner_catalog.summarize_scanner_health(results)

    return {
        "scanners": results,
        "overall_status": summary["overall_status"],
        "available_count": summary["available_count"],
        "total_count": summary["total_count"],
        "enabled_count": summary["enabled_count"],
        "disabled_count": summary["disabled_count"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
