import time

from app.config.application_settings import settings
from app.repositories import crawl_history_repository as history
from app.repositories import crawl_queue_repository as queue
from app.repositories import domain_repository
from app.repositories.crawler_control_repository import (
    reserve_daily_attempt,
    storage_full,
)
from app.services import crawler_cache_service as hints
from app.utils.datetime_utils import now


class CrawlScheduler:
    def __init__(self, run_id, maximum, deadline):
        self.run_id = run_id
        self.maximum = maximum
        self.deadline = deadline
        self.claimed = 0
        self.reason = "queue_empty"
        self.cooldown_hints = {}

    def batch(self):
        config = settings()
        if storage_full():
            self.reason = "storage_limit"
            return
        for _ in range(config.crawler_concurrent_requests):
            if self.claimed >= self.maximum:
                self.reason = "batch_limit"
                return
            if time.time() + min(5, config.crawler_request_timeout) >= self.deadline:
                self.reason = "deadline"
                return
            if domain_repository.paused():
                self.reason = "paused"
                return
            entry = queue.claim(self.run_id)
            if not entry:
                return
            host = entry["domain"]
            if host not in self.cooldown_hints:
                self.cooldown_hints[host] = hints.cooldown_hint(host)
            hinted_until = self.cooldown_hints[host]
            if hinted_until and hinted_until > now():
                # Confirm before changing the persistent schedule or spending a daily attempt.
                until = domain_repository.cooldown(host)
                self.cooldown_hints[host] = until
                if until and until > now():
                    queue.finish(entry, "pending", "deferred", until)
                    continue
            if not reserve_daily_attempt():
                queue.finish(entry, "pending", "daily_limit", now())
                self.reason = "daily_limit"
                return
            self.claimed += 1
            history.record(self.run_id, claimed=1)
            yield entry
