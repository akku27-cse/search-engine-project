import logging
import math
from datetime import UTC, datetime, time
from time import perf_counter

from pymongo.errors import PyMongoError

from app.config.application_settings import settings
from app.models.search_log_model import SearchLog
from app.repositories import search_log_repository, search_repository
from app.services.ranking_service import rank
from app.utils.datetime_utils import now
from app.utils.snippet_generator import snippet

log = logging.getLogger(__name__)


def search(request):
    started = perf_counter()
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
    elapsed = round((perf_counter() - started) * 1000, 3)
    if settings().enable_search_logging:
        try:
            search_log_repository.append(
                SearchLog(executed_at=now(), execution_time_ms=elapsed, result_count=total)
            )
        except PyMongoError:
            log.warning("search_analytics_unavailable")
    log.info("search_completed", extra={"duration_ms": elapsed})
    pages = math.ceil(total / request.limit)
    return {
        "query": request.q,
        "total_results": total,
        "count_scope": "deduplicated_candidates",
        "candidate_limit_reached": len(candidates) > maximum,
        "execution_time_ms": elapsed,
        "results": results,
        "pagination": {
            "page": request.page,
            "limit": request.limit,
            "total_pages": pages,
            "has_previous": request.page > 1,
            "has_next": request.page < pages,
        },
    }
