from fastapi import APIRouter

from app.controllers import suggestion_controller as controller
from app.schemas.common_response_schema import ResponseEnvelope
from app.schemas.search_response_schema import Suggestions

router = APIRouter(tags=["suggestion"])
router.get("/search/suggestions", response_model=ResponseEnvelope[Suggestions])(
    controller.suggestions
)
router.get("/search/popular", response_model=ResponseEnvelope[Suggestions])(controller.popular)
