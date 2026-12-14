from typing import Annotated

from fastapi import Query, Response

from app.config.application_settings import settings
from app.schemas.common_response_schema import success
from app.services import suggestion_service

DEFAULT_LIMIT = min(10, settings().suggestion_max_limit)
Limit = Annotated[int, Query(ge=1, le=settings().suggestion_max_limit)]


def suggestions(
    response: Response,
    q: Annotated[str, Query(min_length=1, max_length=settings().search_max_query_length)],
    limit: Limit = DEFAULT_LIMIT,
):
    data, response.headers["X-Cache"] = suggestion_service.suggest(q, limit)
    return success("Suggestions retrieved", data)


def popular(response: Response, limit: Limit = DEFAULT_LIMIT):
    message, data, response.headers["X-Cache"] = suggestion_service.popular(limit)
    return success(message, data)
