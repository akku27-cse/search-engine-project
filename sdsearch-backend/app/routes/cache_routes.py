from fastapi import APIRouter, Depends

from app.controllers import cache_controller as controller
from app.schemas.cache_response_schema import (
    CacheInvalidation,
    CacheStatistics,
    CacheStatus,
)
from app.schemas.common_response_schema import ResponseEnvelope
from app.security.admin_authentication import require_admin

router = APIRouter(tags=["cache"], prefix="/admin/cache", dependencies=[Depends(require_admin)])
router.get("/status", response_model=ResponseEnvelope[CacheStatus])(controller.status)
router.get("/statistics", response_model=ResponseEnvelope[CacheStatistics])(controller.statistics)
router.post("/invalidate", response_model=ResponseEnvelope[CacheInvalidation])(
    controller.invalidate
)
