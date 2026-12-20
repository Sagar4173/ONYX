from fastapi import APIRouter

from .analytics import router as analytics_router
from .branches import router as branches_router
from .crud import router as crud_router
from .inspection import router as inspection_router
from .team import router as team_router
from .templates import router as templates_router

router = APIRouter(prefix="/projects", tags=["Projects"])
# Register static /templates routes before /{project_id} CRUD routes so the
# path parameter does not shadow template lookups.
router.include_router(templates_router)
router.include_router(crud_router)
router.include_router(branches_router)
router.include_router(inspection_router)
router.include_router(team_router)
router.include_router(analytics_router)

__all__ = ["router"]
