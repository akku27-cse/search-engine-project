import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime

from app.config.application_settings import settings

request_id = ContextVar("request_id", default=None)


class EventFormatter(logging.Formatter):
    def format(self, record):
        event = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "module": record.name,
            "request_id": getattr(record, "run_id", request_id.get()),
            "event": record.msg,
        }
        for key in ("duration_ms", "error_type", "status", "method", "route", "outcome", "counts"):
            if hasattr(record, key):
                event[key] = getattr(record, key)
        return json.dumps(event, default=str)


def configure_logging():
    logger = logging.getLogger("app")
    handler = logging.StreamHandler()
    handler.setFormatter(EventFormatter())
    logger.handlers = [handler]
    logger.setLevel(settings().log_level)
    logger.propagate = False
    logging.getLogger("uvicorn.access").disabled = True
    # Transport libraries can emit entire URLs, MongoDB commands or SSM response bodies.
    for name in (
        "pymongo",
        "botocore",
        "boto3",
        "scrapy",
        "trafilatura",
        "urllib3",
        "twisted",
        "redis",
        "httpx",
        "httpcore",
        "upstash_redis",
    ):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)
