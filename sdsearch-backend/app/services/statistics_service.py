from app.config.application_settings import settings
from app.exceptions.application_exceptions import ApplicationError
from app.repositories import (
    domain_repository,
    search_log_repository,
    statistics_repository,
)
from app.schemas.statistics_response_schema import PublicStatistics
from app.services import crawler_cache_service
from app.services.cache_service import cached
from app.utils.datetime_utils import now


def overview():
    return cached(
        "statistics",
        {},
        PublicStatistics,
        statistics_repository.public_counts,
        settings().cache_statistics_ttl_seconds,
    )


def crawler_status():
    total, mean = (
        search_log_repository.summary() if settings().enable_search_logging else (None, None)
    )
    return {
        "enabled": settings().crawler_enabled,
        "paused": domain_repository.paused(),
        "scheduled": settings().crawler_auto_schedule,
        "queues": statistics_repository.queue_counts(),
        "recent_progress": crawler_cache_service.last_progress(),
        "last_successful_crawl_at": statistics_repository.last_success(),
        "total_searches": total,
        "average_search_execution_ms": mean,
    }


def readiness():
    if not statistics_repository.ready():
        raise ApplicationError(503, "DATABASE_NOT_READY", "Search database requires initialization")
    return {"status": "ready", "database_ready": True, "checked_at": now()}
