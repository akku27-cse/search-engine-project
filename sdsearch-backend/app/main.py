from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config.application_settings import settings
from app.config.logging_configuration import configure_logging
from app.exceptions.exception_handlers import install_handlers
from app.middleware.rate_limit_middleware import RateLimitMiddleware
from app.middleware.request_context_middleware import RequestContextMiddleware
from app.middleware.request_logging_middleware import RequestLoggingMiddleware
from app.routes.api_router import router

config = settings()
configure_logging()
app = FastAPI(
    title=config.app_name,
    version=config.app_version,
    description="Search the independent SDSearch web index.",
)
install_handlers(app)
app.include_router(router, prefix=config.api_prefix)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_allowed_origins,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-Admin-Key", "X-Request-ID"],
    expose_headers=["X-Request-ID", "X-Cache", "Retry-After"],
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=config.api_host,
        port=config.api_port,
        reload=config.debug,
        access_log=False,
    )
