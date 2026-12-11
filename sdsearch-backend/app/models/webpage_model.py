from datetime import datetime

from pydantic import BaseModel


class Webpage(BaseModel):
    url: str
    normalized_url: str
    canonical_url: str
    domain: str
    title: str
    description: str
    content: str
    keywords: list[str]
    headings: list[str]
    language: str | None
    outgoing_links: list[str]
    content_hash: str
    content_length: int
    quality_score: float
    authority_score: float
    published_at: datetime | None
    last_modified_at: datetime | None
    first_crawled_at: datetime
    last_crawled_at: datetime
    next_crawl_at: datetime
    http_status: int
    is_indexable: bool = True
    is_active: bool = True
    snippet_limit: int | None = None
    suggestion_terms: list[str]
