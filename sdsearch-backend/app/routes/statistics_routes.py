from fastapi import APIRouter

from app.controllers import statistics_controller as controller
from app.schemas.common_response_schema import ResponseEnvelope
from app.schemas.statistics_response_schema import PublicStatistics

router = APIRouter(tags=["statistics"])
router.get("/statistics", response_model=ResponseEnvelope[PublicStatistics])(controller.statistics)
