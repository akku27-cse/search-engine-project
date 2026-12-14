from fastapi import Response

from app.schemas.common_response_schema import success
from app.services.statistics_service import overview


def statistics(response: Response):
    data, response.headers["X-Cache"] = overview()
    return success("Index statistics retrieved", data)
