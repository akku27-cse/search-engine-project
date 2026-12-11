from datetime import datetime

from pydantic import BaseModel


class CrawlRun(BaseModel):
    started_at: datetime
    finished_at: datetime | None = None
    status: str = "running"
    claimed: int = 0
    indexed: int = 0
    duplicates: int = 0
    failed: int = 0
    blocked: int = 0
