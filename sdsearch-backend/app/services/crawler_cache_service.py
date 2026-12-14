import json
import math
from time import time

from app.cache.cache_key_builder import key
from app.config.application_settings import settings
from app.database import redis_client as redis
from app.repositories import crawl_queue_repository as queue
from app.utils.datetime_utils import now, parse_timestamp


def enabled():
    return settings().crawler_redis_deduplication_enabled and redis.available()


def discovered(urls, depth):
    unique = list(dict.fromkeys(urls))
    # Batch known links. Mongo confirms their depth and priority before skipping
    # an upsert, including after a queue restore or a shallower discovery.
    if enabled() and len(unique) > 1:
        values = redis.execute("MGET", *(key("crawler:visited", url) for url in unique))
        if isinstance(values, list) and len(values) == len(unique):
            hints = [url for url, value in zip(unique, values) if value == "1"]
            if hints:
                existing = queue.known_at_depth(hints, depth)
                unique = [url for url in unique if url not in existing]
    return queue.enqueue([(url, url) for url in unique], depth)


def visited(url):
    if enabled():
        redis.execute(
            "SET",
            key("crawler:visited", url),
            "1",
            "EX",
            settings().crawler_visited_url_ttl_seconds,
        )


def remember_cooldown(host, until):
    seconds = math.ceil((until - now()).total_seconds())
    if enabled() and seconds > 0:
        redis.execute(
            "SET",
            key("crawler:domain", host),
            until.isoformat(),
            "EX",
            min(seconds, settings().crawler_visited_url_ttl_seconds),
        )


def cooldown_hint(host):
    if enabled():
        value = redis.execute("GET", key("crawler:domain", host))
        if isinstance(value, str):
            return parse_timestamp(value)
    return None


def progress(run_id, claimed, reason):
    if enabled():
        data = json.dumps(
            {"run_id": run_id, "claimed": claimed, "outcome": reason, "at": int(time())}
        )
        redis.execute(
            "SET", key("crawler:progress"), data, "EX", settings().crawler_visited_url_ttl_seconds
        )


def last_progress():
    if enabled():
        raw = redis.execute("GET", key("crawler:progress"))
        if isinstance(raw, str) and len(raw) <= 512:
            from app.schemas.crawler_response_schema import CrawlProgress

            try:
                return CrawlProgress.model_validate_json(raw, strict=True)
            except ValueError:
                redis.execute("DEL", key("crawler:progress"))
    return None
