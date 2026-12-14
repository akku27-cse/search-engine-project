import logging

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from app.config.application_settings import settings
from app.schemas.common_response_schema import error
from app.services.rate_limit_service import retry_after

log = logging.getLogger(__name__)
CATEGORIES = {
    "/search": "search",
    "/search/suggestions": "suggestion",
    "/search/popular": "suggestion",
    "/statistics": "statistics",
}


def client_identity(scope):
    event = scope.get("aws.event")
    if event is not None:
        context = event.get("requestContext", {})
        return context.get("http", {}).get("sourceIp") or "unknown"
    # Some ASGI launchers rewrite scope.client from forwarding headers. Group
    # forwarded local traffic into one bucket unless Gateway supplied the identity.
    if "x-forwarded-for" in Headers(scope=scope):
        return "proxied"
    client = scope.get("client")
    return client[0] if client else "unknown"


class RateLimitMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        config = settings()
        if scope["type"] == "http" and config.redis_enabled and config.rate_limit_enabled:
            path = scope["path"].removeprefix(scope.get("root_path", "")).rstrip("/")
            if path.startswith(config.api_prefix + "/"):
                relative = path[len(config.api_prefix) :]
                category = "admin" if relative.startswith("/admin/") else CATEGORIES.get(relative)
                if category:
                    wait = await run_in_threadpool(retry_after, category, client_identity(scope))
                    if wait:
                        log.debug("rate_limit_rejected", extra={"outcome": category})
                        body = error(
                            "RATE_LIMIT_EXCEEDED", "Too many requests. Please try again later."
                        )
                        body["error"]["retry_after_seconds"] = wait
                        return await JSONResponse(
                            body, status_code=429, headers={"Retry-After": str(wait)}
                        )(scope, receive, send)
        return await self.app(scope, receive, send)
