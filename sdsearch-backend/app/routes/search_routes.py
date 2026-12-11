from fastapi import APIRouter

from app.controllers import search_controller as controller
from app.schemas.common_response_schema import ResponseEnvelope
from app.schemas.search_response_schema import SearchResponse

router = APIRouter(tags=["search"])
router.get("/search", response_model=ResponseEnvelope[SearchResponse])(controller.search_pages)
