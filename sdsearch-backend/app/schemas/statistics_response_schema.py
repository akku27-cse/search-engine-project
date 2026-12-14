from datetime import datetime

from pydantic import BaseModel


class PublicStatistics(BaseModel):
    total_indexed_webpages: int
    active_indexed_webpages: int
    total_discovered_domains: int


class Health(BaseModel):
    redis: str
    cache: str
    status: str
    database_ready: bool
    checked_at: datetime
