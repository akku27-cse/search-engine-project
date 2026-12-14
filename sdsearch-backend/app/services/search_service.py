import logging
import math
from datetime import UTC, datetime, time
from time import perf_counter

from pymongo.errors import PyMongoError

from app.config.application_settings import settings
from app.models.search_log_model import SearchLog
from app.repositories import search_log_repository, search_repository
from app.schemas.search_response_schema import SearchPage
from app.services import cache_service, popularity_service
from app.services.ranking_service import rank
from app.utils.datetime_utils import now
from app.utils.snippet_generator import snippet

log = logging.getLogger(__name__)


def _retrieve(request):
    filters = {}
    if request.domain:
        filters["domain"] = request.domain
    if request.language:
        filters["language"] = request.language.lower()
    dates = {}
    if request.date_from:
        dates["$gte"] = datetime.combine(request.date_from, time.min, UTC)
    if request.date_to:
        dates["$lte"] = datetime.combine(request.date_to, time.max, UTC)
    if dates:
        filters["published_at"] = dates
    candidates = search_repository.candidates(request.q, filters)
    maximum = settings().search_max_candidates
    ordered = rank(candidates[:maximum], request.q, request.sort)
    offset = (request.page - 1) * request.limit
    page = ordered[offset : offset + request.limit]
    excerpts = search_repository.excerpts([r["_id"] for r in page]) if page else {}
    results = []
    for row in page:
        excerpt = excerpts.get(row["_id"])
        if excerpt is None:
            continue
        sample, matches = snippet(
            excerpt.get("content"),
            excerpt.get("description"),
            request.q,
            excerpt.get("snippet_limit"),
        )
        results.append(
            {
                **row,
                "id": str(row["_id"]),
                "snippet": sample,
                "highlighted_terms": matches,
                "ranking_score": round(row["ranking_score"], 6),
            }
        )
    total = len(ordered)
    pages = math.ceil(total / request.limit)
    return {
        "total_results": total,
        "count_scope": "deduplicated_candidates",
        "candidate_limit_reached": len(candidates) > maximum,
        "results": results,
        "pagination": {
            "page": request.page,
            "limit": request.limit,
            "total_pages": pages,
            "has_previous": request.page > 1,
            "has_next": request.page < pages,
        },
    }


def search(request):
    started = perf_counter()
    config = settings()
    parameters = request.model_dump(mode="json")
    parameters["language"] = (request.language or "").lower()
    parameters.update(
        ranking_version=config.ranking_config_version,
        weights=config.ranking_weights,
        diversity=config.ranking_domain_diversity,
        candidates=config.search_max_candidates,
    )
    data, status = cache_service.cached(
        "search",
        parameters,
        SearchPage,
        lambda: _retrieve(request),
        lambda page: (
            config.cache_search_ttl_seconds
            if page["results"]
            else config.cache_empty_search_ttl_seconds
        ),
        eligible=request.page <= config.cache_max_search_page,
        lock=True,
    )
    popularity_service.record(request.q)
    elapsed = round((perf_counter() - started) * 1000, 3)
    if config.enable_search_logging:
        try:
            search_log_repository.append(
                SearchLog(
                    executed_at=now(), execution_time_ms=elapsed, result_count=data["total_results"]
                )
            )
        except PyMongoError:
            log.warning("search_analytics_unavailable")
    return {**data, "query": request.q, "execution_time_ms": elapsed}, status
