from typing import Annotated

from fastapi import Query

from app.config.application_settings import settings
from app.schemas.common_response_schema import success
from app.services.suggestion_service import suggest

DEFAULT_LIMIT = min(10, settings().suggestion_max_limit)
Limit = Annotated[int, Query(ge=1, le=settings().suggestion_max_limit)]


def suggestions(
    q: Annotated[str, Query(min_length=1, max_length=settings().search_max_query_length)],
    limit: Limit = DEFAULT_LIMIT,
):
    return success("Suggestions retrieved", suggest(q, limit))


def popular(limit: Limit = DEFAULT_LIMIT):
    return success("Popular indexed terms retrieved", suggest("", limit))
