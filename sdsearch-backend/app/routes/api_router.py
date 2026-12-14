from fastapi import APIRouter

from app.routes import (
    cache_routes,
    crawler_routes,
    health_routes,
    search_routes,
    statistics_routes,
    suggestion_routes,
    webpage_routes,
)
from app.schemas.common_response_schema import ErrorEnvelope

router = APIRouter(
    responses={
        status: {"model": ErrorEnvelope} for status in (401, 404, 409, 413, 422, 429, 500, 503, 504)
    }
)
for module in (
    cache_routes,
    search_routes,
    suggestion_routes,
    webpage_routes,
    statistics_routes,
    health_routes,
    crawler_routes,
):
    router.include_router(module.router)
