from datetime import datetime

from pydantic import BaseModel

from app.models.crawl_history_model import CrawlRun
from app.models.crawl_queue_model import QueueEntry


class QueueRecord(QueueEntry):
    id: str


class RunRecord(CrawlRun):
    id: str


class Dispatch(BaseModel):
    run_id: str


class CrawlUpdate(BaseModel):
    affected: int


class CrawlProgress(BaseModel):
    run_id: str
    claimed: int
    outcome: str
    at: int


class CrawlState(BaseModel):
    recent_progress: CrawlProgress | None = None
    enabled: bool
    paused: bool
    scheduled: bool
    queues: dict[str, int]
    last_successful_crawl_at: datetime | None
    total_searches: int | None = None
    average_search_execution_ms: float | None = None
