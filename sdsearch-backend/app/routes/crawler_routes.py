from fastapi import APIRouter, Depends

from app.controllers import crawler_controller as controller
from app.schemas.common_response_schema import ResponseEnvelope
from app.schemas.crawler_response_schema import (
    CrawlState,
    CrawlUpdate,
    Dispatch,
    QueueRecord,
    RunRecord,
)
from app.security.admin_authentication import require_admin

router = APIRouter(tags=["crawler"], prefix="/admin/crawler", dependencies=[Depends(require_admin)])
router.post("/seeds", response_model=ResponseEnvelope[CrawlUpdate])(controller.seeds)
router.post("/start", response_model=ResponseEnvelope[Dispatch], status_code=202)(controller.start)
router.get("/status", response_model=ResponseEnvelope[CrawlState])(controller.status)
router.get("/queue", response_model=ResponseEnvelope[list[QueueRecord]])(controller.queue)
router.get("/history", response_model=ResponseEnvelope[list[RunRecord]])(controller.history)
router.post("/retry", response_model=ResponseEnvelope[CrawlUpdate])(controller.retry)
router.post("/recrawl", response_model=ResponseEnvelope[CrawlUpdate])(controller.recrawl)
router.post("/pause", response_model=ResponseEnvelope[CrawlUpdate])(controller.pause)
router.post("/resume", response_model=ResponseEnvelope[CrawlUpdate])(controller.resume)
