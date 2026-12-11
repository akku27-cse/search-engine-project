from datetime import datetime

from pydantic import BaseModel


class Domain(BaseModel):
    host: str
    discovered_at: datetime
    allowed: bool = True
    inbound_domains: list[str] = []
    retry_after: datetime | None = None
