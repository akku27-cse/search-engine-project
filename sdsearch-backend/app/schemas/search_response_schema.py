from datetime import datetime

from pydantic import BaseModel


class Pagination(BaseModel):
    page: int
    limit: int
    total_pages: int
    has_next: bool
    has_previous: bool


class SearchResult(BaseModel):
    id: str
    title: str
    url: str
    domain: str
    snippet: str
    highlighted_terms: list[str]
    language: str | None
    ranking_score: float
    published_at: datetime | None
    last_crawled_at: datetime


class SearchResponse(BaseModel):
    query: str
    total_results: int
    count_scope: str
    candidate_limit_reached: bool
    execution_time_ms: float
    pagination: Pagination
    results: list[SearchResult]


class Suggestions(BaseModel):
    suggestions: list[str]
