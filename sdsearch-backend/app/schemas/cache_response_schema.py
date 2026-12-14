from typing import Literal

from pydantic import BaseModel


class CacheStatus(BaseModel):
    redis_enabled: bool
    cache_enabled: bool
    provider: str
    connection: Literal["disabled", "connected", "unavailable"]


class CacheStatistics(CacheStatus):
    metrics_scope: Literal["process"]
    hits: int | None
    misses: int | None
    bypasses: int | None
    hit_ratio: float | None
    operation_failures: int | None
    ttl_seconds: dict[str, int]


class CacheInvalidation(BaseModel):
    revision: str
