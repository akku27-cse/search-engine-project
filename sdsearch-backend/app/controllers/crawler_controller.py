from typing import Annotated

from fastapi import Query

from app.models.crawl_queue_model import QueueStatus
from app.schemas.common_response_schema import success
from app.schemas.crawler_request_schema import SeedRequest, StartRequest, UrlRequest
from app.services import crawler_service
from app.services.statistics_service import crawler_status

Offset = Annotated[int, Query(ge=0, le=10000)]
Limit = Annotated[int, Query(ge=1, le=100)]


def seeds(body: SeedRequest):
    return success("Seed URLs accepted", crawler_service.add_seeds(body.urls))


def start(body: StartRequest | None = None):
    return success(
        "Crawler batch dispatched", crawler_service.start((body or StartRequest()).max_pages)
    )


def status():
    return success("Crawler status retrieved", crawler_status())


def queue(status: QueueStatus | None = None, offset: Offset = 0, limit: Limit = 25):
    return success("Queue entries retrieved", crawler_service.records(status, offset, limit))


def history(offset: Offset = 0, limit: Limit = 25):
    return success("Crawl history retrieved", crawler_service.runs(offset, limit))


def retry(body: UrlRequest):
    return success("URL scheduled for retry", crawler_service.requeue(body.url, True))


def recrawl(body: UrlRequest):
    return success("URL scheduled for recrawl", crawler_service.requeue(body.url, False))


def pause():
    return success("Crawler paused", crawler_service.pause(True))


def resume():
    return success("Crawler pause cleared", crawler_service.pause(False))
