from fastapi import APIRouter, Depends

from app.controllers import webpage_controller as controller
from app.schemas.common_response_schema import ResponseEnvelope
from app.schemas.crawler_response_schema import CrawlUpdate
from app.schemas.webpage_response_schema import WebpageDetails
from app.security.admin_authentication import require_admin

router = APIRouter(tags=["webpage"])
router.get("/webpages/{webpage_id}", response_model=ResponseEnvelope[WebpageDetails])(
    controller.get_webpage
)
router.delete(
    "/admin/webpages/{webpage_id}",
    response_model=ResponseEnvelope[CrawlUpdate],
    dependencies=[Depends(require_admin)],
)(controller.remove_webpage)
