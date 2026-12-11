from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config.application_settings import settings
from app.security.crawler_url_security import public_url


class SeedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    urls: list[str] = Field(min_length=1, max_length=100)

    @field_validator("urls")
    @classmethod
    def check_urls(cls, urls):
        for url in urls:
            public_url(url)
        return urls


class UrlRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=2048)

    @field_validator("url")
    @classmethod
    def check_url(cls, value):
        return public_url(value)


class StartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_pages: int = Field(
        default=settings().crawler_max_pages_per_run, ge=1, le=settings().crawler_max_pages_per_run
    )
