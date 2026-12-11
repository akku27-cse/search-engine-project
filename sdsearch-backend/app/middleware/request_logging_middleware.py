import logging
from time import perf_counter

from starlette.responses import JSONResponse

from app.schemas.common_response_schema import error

log = logging.getLogger(__name__)


class RequestLoggingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        start = perf_counter()
        status = 500
        started = False

        async def observe(message):
            nonlocal status, started
            if message["type"] == "http.response.start":
                status, started = message["status"], True
            await send(message)

        try:
            await self.app(scope, receive, observe)
        except Exception as exc:
            log.error("unexpected_exception", extra={"error_type": type(exc).__name__})
            if not started:
                await JSONResponse(
                    error("INTERNAL_ERROR", "Request could not be completed"), status_code=500
                )(scope, receive, observe)
        finally:
            log.info(
                "http_request",
                extra={
                    "method": scope["method"],
                    "route": getattr(scope.get("route"), "path", None),
                    "status": status,
                    "duration_ms": round((perf_counter() - start) * 1000, 3),
                },
            )
