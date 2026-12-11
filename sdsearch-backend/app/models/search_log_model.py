from datetime import datetime

from pydantic import BaseModel


class SearchLog(BaseModel):
    executed_at: datetime
    execution_time_ms: float
    result_count: int
