from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class QueueStatus(StrEnum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"
    blocked = "blocked"


class QueueEntry(BaseModel):
    normalized_url: str
    original_url: str
    domain: str
    depth: int
    priority: int
    status: QueueStatus = QueueStatus.pending
    retry_count: int = 0
    discovered_at: datetime
    next_eligible_at: datetime
    lease_expires_at: datetime | None = None
    worker_id: str | None = None
    last_error: str | None = None
    completed_at: datetime | None = None
