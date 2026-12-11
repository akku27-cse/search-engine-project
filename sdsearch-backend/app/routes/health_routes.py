from fastapi import APIRouter

from app.controllers import health_controller as controller
from app.schemas.common_response_schema import ResponseEnvelope
from app.schemas.statistics_response_schema import Health

router = APIRouter(tags=["health"])
router.get("/health", response_model=ResponseEnvelope[Health])(controller.health)
