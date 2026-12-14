import logging

import scrapy
from scrapy import signals
from scrapy.exceptions import DontCloseSpider

from app.crawler.crawl_scheduler import CrawlScheduler
from app.crawler.middlewares.crawler_security_middleware import DomainBackoff
from app.repositories import crawl_history_repository as history
from app.repositories import crawl_queue_repository as queue
from app.repositories import webpage_repository
from app.security.crawler_url_security import UnsafeDestination
from app.services import crawler_cache_service as hints

log = logging.getLogger(__name__)


class WebCrawlerSpider(scrapy.Spider):
    name = "sdsearch"

    def __init__(self, run_id, maximum, deadline, **kwargs):
        super().__init__(**kwargs)
        self.run_id = run_id
        self.scheduler = CrawlScheduler(run_id, maximum, deadline)
        self.fatal = False

    @classmethod
    def from_crawler(cls, crawler, *args, **kwargs):
        spider = super().from_crawler(crawler, *args, **kwargs)
        crawler.signals.connect(spider.refill, signal=signals.spider_idle)
        crawler.signals.connect(spider.item_error, signal=signals.item_error)
        crawler.signals.connect(spider.spider_error, signal=signals.spider_error)
        return spider

    def requests(self):
        try:
            for entry in self.scheduler.batch():
                yield scrapy.Request(
                    entry["normalized_url"],
                    callback=self.parse,
                    errback=self.failed,
                    meta={"entry": entry},
                    dont_filter=True,
                )
        except Exception:
            self.fatal = True
            raise

    async def start(self):
        for request in self.requests():
            yield request

    def refill(self):
        scheduled = False
        if not self.fatal:
            for request in self.requests():
                self.crawler.engine.crawl(request)
                scheduled = True
        if scheduled:
            hints.progress(self.run_id, self.scheduler.claimed, "running")
            raise DontCloseSpider

    def parse(self, response):
        entry = response.meta["entry"]
        if response.status in {401, 403, 404, 410, 451}:
            webpage_repository.exclude_resource(entry["normalized_url"], response.url)
            queue.finish(
                entry,
                "blocked" if response.status in {401, 403, 451} else "completed",
                f"http_{response.status}",
            )
            if response.status in {401, 403, 451}:
                history.record(self.run_id, blocked=1)
        elif response.status != 200:
            queue.fail(entry, f"http_{response.status}")
            history.record(self.run_id, failed=1)
        else:
            yield {"entry": entry, "response": response}

    def failed(self, failure):
        entry = failure.request.meta["entry"]
        error = failure.value
        if isinstance(error, DomainBackoff) and not error.attempted:
            queue.finish(entry, "pending", "deferred", error.until)
            return
        if isinstance(error, UnsafeDestination):
            webpage_repository.hide(entry["normalized_url"])
            queue.finish(entry, "blocked", str(error))
            history.record(self.run_id, blocked=1)
            log.warning("crawl_rejected", extra={"error_type": type(error).__name__})
        else:
            until = error.until if isinstance(error, DomainBackoff) else None
            queue.fail(entry, type(error).__name__, until)
            history.record(self.run_id, failed=1)
            log.warning("crawl_failed", extra={"error_type": type(error).__name__})

    def item_error(self, item, response, spider, failure):
        queue.fail(item["entry"], type(failure.value).__name__)
        history.record(self.run_id, failed=1)
        log.error("content_processing_failed", extra={"error_type": type(failure.value).__name__})

    def spider_error(self, failure, response, spider):
        self.fatal = True
        log.error("spider_callback_failed", extra={"error_type": type(failure.value).__name__})
