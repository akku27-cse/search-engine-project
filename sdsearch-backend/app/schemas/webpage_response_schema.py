from datetime import datetime

from pydantic import BaseModel


class WebpageDetails(BaseModel):
    id: str
    title: str
    url: str
    canonical_url: str
    domain: str
    description: str
    language: str | None
    published_at: datetime | None
    last_crawled_at: datetime
