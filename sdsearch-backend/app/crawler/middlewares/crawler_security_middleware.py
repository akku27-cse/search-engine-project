import asyncio
import time
from datetime import timedelta
from urllib.parse import urljoin, urlsplit

from protego import Protego
from scrapy import Request
from scrapy.utils.defer import deferred_to_future

from app.config.application_settings import settings
from app.repositories import domain_repository, webpage_repository
from app.security.crawler_url_security import UnsafeDestination, public_url
from app.services import crawler_cache_service as hints
from app.utils.datetime_utils import now, parse_timestamp


class DomainBackoff(Exception):
    def __init__(self, until, attempted=False):
        self.until = until
        self.attempted = attempted
        super().__init__("Domain backoff")


def retry_time(value: bytes | None):
    text = (value or b"").decode("ascii", "ignore").strip()
    stamp = now()
    if text.isascii() and text.isdigit():
        return stamp + timedelta(seconds=min(int(text[:12]), 315360000))
    return max(stamp, parse_timestamp(text) or stamp + timedelta(minutes=5))


class CrawlerSecurityMiddleware:
    def __init__(self, crawler):
        self.crawler = crawler
        self.policies = {}
        self.next_request = {}

    @classmethod
    def from_crawler(cls, crawler):
        return cls(crawler)

    async def process_request(self, request, spider):
        parts = urlsplit(public_url(request.url))
        host = parts.hostname
        if webpage_repository.removed([request.url]):
            raise UnsafeDestination("operator_removal")
        if not domain_repository.permits(host):
            raise UnsafeDestination("Domain excluded")
        until = domain_repository.cooldown(host)
        if until and until > now():
            raise DomainBackoff(until)
        if request.meta.get("robots_request"):
            return
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self.policies:
            self.next_request[origin] = time.monotonic() + settings().crawler_download_delay
            self.policies[origin] = asyncio.create_task(self.robots(origin))
        rules = await self.policies[origin]
        agent = settings().crawler_user_agent.split("/")[0]
        if not rules.can_fetch(request.url, agent):
            raise UnsafeDestination("Disallowed by robots policy")
        if request.meta.get("entry"):
            request.meta["sitemaps"] = list(rules.sitemaps or ())[
                : settings().crawler_max_links_per_page
            ]
        interval = max(settings().crawler_download_delay, rules.crawl_delay(agent) or 0)
        start = max(time.monotonic(), self.next_request.get(origin, 0))
        self.next_request[origin] = start + interval
        await asyncio.sleep(max(0, start - time.monotonic()))
        until = domain_repository.cooldown(host)
        if until and until > now():
            raise DomainBackoff(until)
        if domain_repository.paused():
            raise DomainBackoff(now() + timedelta(seconds=30))
        return

    async def robots(self, origin):
        url = origin + "/robots.txt"
        for _ in range(6):
            req = Request(
                url, dont_filter=True, meta={"robots_request": True, "dont_redirect": True}
            )
            response = await deferred_to_future(self.crawler.engine.download(req))
            if response.status in {404, 410}:
                return Protego.parse("")
            if response.status in {301, 302, 303, 307, 308}:
                target = response.headers.get("Location", b"").decode("latin-1")
                if not target:
                    break
                url = public_url(urljoin(url, target))
                continue
            if response.status == 200:
                return Protego.parse(response.text)
            if response.status in {401, 403}:
                raise UnsafeDestination("Restricted robots policy")
            raise OSError("Robots policy unavailable")
        raise UnsafeDestination("Robots redirect limit")

    def process_response(self, request, response, spider):
        if response.status == 429 or (response.status == 503 and "Retry-After" in response.headers):
            until = retry_time(response.headers.get("Retry-After"))
            host = urlsplit(request.url).hostname
            domain_repository.pause_until(host, until)
            hints.remember_cooldown(host, until)
            raise DomainBackoff(until, attempted=True)
        return response
