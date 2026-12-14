from collections import Counter

from app.config.application_settings import settings
from app.repositories.search_repository import suggestion_sample
from app.schemas.search_response_schema import Suggestions
from app.services import cache_service, popularity_service
from app.utils.text_normalizer import clean


def _indexed(prefix, limit):
    counts = Counter(
        term
        for row in suggestion_sample(prefix)
        for term in set(row.get("suggestion_terms", []))
        if term.startswith(prefix)
    )
    return {"suggestions": sorted(counts, key=lambda term: (-counts[term], term))[:limit]}


def suggest(query, limit):
    prefix = clean(query).casefold()
    return cache_service.cached(
        "suggestions",
        [prefix, limit],
        Suggestions,
        lambda: _indexed(prefix, limit),
        settings().cache_suggestion_ttl_seconds,
    )


def popular(limit):
    config = settings()
    if config.enable_popular_search_tracking:
        data, status = popularity_service.popular(limit)
        return "Aggregated popular search topics", data, status
    data, status = cache_service.cached(
        "indexed-terms",
        limit,
        Suggestions,
        lambda: _indexed("", limit),
        config.cache_popular_search_ttl_seconds,
    )
    return "Popular indexed terms retrieved", data, status
