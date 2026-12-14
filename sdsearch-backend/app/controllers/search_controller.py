from typing import Annotated

from fastapi import Query, Response

from app.schemas.common_response_schema import success
from app.schemas.search_request_schema import SearchRequest
from app.services.search_service import search


def search_pages(request: Annotated[SearchRequest, Query()], response: Response):
    data, response.headers["X-Cache"] = search(request)
    return success("Search completed successfully", data)
