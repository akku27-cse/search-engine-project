import logging

from botocore.exceptions import BotoCoreError, ClientError
from fastapi.exceptions import RequestValidationError
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse

from app.exceptions.application_exceptions import ApplicationError
from app.schemas.common_response_schema import error

log = logging.getLogger(__name__)


def install_handlers(app):
    @app.exception_handler(ApplicationError)
    async def application_error(request, exc):
        if exc.status in {401, 403}:
            log.warning("authentication_rejected")
        return JSONResponse(error(exc.code, exc.message, exc.details), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        issues = exc.errors()
        invalid_search = any(issue["loc"][-1:] == ("q",) for issue in issues)
        code = "INVALID_SEARCH_QUERY" if invalid_search else "INVALID_INPUT"
        details = ", ".join(str(i["loc"][-1])[:40] for i in issues[:5] if i["loc"])
        if invalid_search:
            return JSONResponse(
                error(
                    code,
                    "Invalid search query",
                    "Supply a nonempty query within the configured limit using balanced quotes",
                ),
                status_code=422,
            )
        return JSONResponse(error(code, "Invalid request parameters", details), status_code=422)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return JSONResponse(
            error("HTTP_ERROR", "Request could not be served"),
            status_code=exc.status_code,
            headers=exc.headers,
        )

    async def unavailable(request, exc):
        log.error("dependency_unavailable", extra={"error_type": type(exc).__name__})
        return JSONResponse(
            error("SERVICE_UNAVAILABLE", "Service temporarily unavailable"), status_code=503
        )

    for kind in (PyMongoError, BotoCoreError, ClientError):
        app.add_exception_handler(kind, unavailable)
