from datetime import datetime

from pydantic import BaseModel, FiniteFloat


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
    ranking_score: FiniteFloat
    published_at: datetime | None
    last_crawled_at: datetime


class SearchPage(BaseModel):
    total_results: int
    count_scope: str
    candidate_limit_reached: bool
    pagination: Pagination
    results: list[SearchResult]


class SearchResponse(SearchPage):
    query: str
    execution_time_ms: float


class Suggestions(BaseModel):
    suggestions: list[str]
