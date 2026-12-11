from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.config.application_settings import settings
from app.utils.text_normalizer import clean, terms
from app.utils.url_normalizer import normalize_host


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: str = Field(min_length=1, max_length=settings().search_max_query_length)
    page: int = Field(default=1, ge=1)
    limit: int = Field(
        default=settings().search_default_limit, ge=1, le=settings().search_max_limit
    )
    sort: Literal["relevance", "freshness"] = "relevance"
    domain: str | None = Field(None, max_length=253)
    language: str | None = Field(
        None, pattern=r"^[a-zA-Z]{2,8}(-[a-zA-Z0-9]{1,8})*$", max_length=35
    )
    date_from: date | None = None
    date_to: date | None = None

    @field_validator("q")
    @classmethod
    def check_query(cls, value):
        value = clean(value)
        if not terms(value) or value.count('"') % 2:
            raise ValueError("Enter words or a complete quoted phrase")
        return value

    @field_validator("domain")
    @classmethod
    def check_domain(cls, value):
        return normalize_host(value) if value else None

    @model_validator(mode="after")
    def check_window(self):
        if (self.page - 1) * self.limit >= settings().search_max_candidates:
            raise ValueError("Requested page exceeds the search window")
        if self.date_from and self.date_to and self.date_to < self.date_from:
            raise ValueError("End date precedes start date")
        return self
