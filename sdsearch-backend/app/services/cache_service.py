import logging
import random
from collections import OrderedDict
from threading import Lock
from time import monotonic, sleep

from app.cache.cache_key_builder import key
from app.config.application_settings import settings
from app.database import redis_client as redis
from app.repositories import index_revision_repository as revisions
from app.services import distributed_lock_service as locks

log = logging.getLogger(__name__)
_recent_searches = OrderedDict()
_recent_lock = Lock()


def seen_recently(parameters):
    digest = key("search-admission", parameters)
    with _recent_lock:
        repeated = digest in _recent_searches
        _recent_searches[digest] = None
        _recent_searches.move_to_end(digest)
        if len(_recent_searches) > 1024:
            _recent_searches.popitem(last=False)
        return repeated


def outcome(data, status):
    redis.count(status)
    log.debug("cache_lookup", extra={"outcome": status})
    return data, status


def read(cache_key, schema):
    raw = redis.execute("GET", cache_key)
    if raw is None or raw is redis.UNAVAILABLE:
        return raw
    try:
        if not isinstance(raw, str) or len(raw.encode()) > settings().cache_max_value_bytes:
            raise ValueError("Invalid cache value")
        return schema.model_validate_json(raw, strict=True)
    except ValueError:
        redis.execute("DEL", cache_key)
        redis.count("invalid_entries")
        return None


def cached(category, parameters, schema, load, ttl, *, eligible=True, lock=False):
    config = settings()
    if not eligible or not config.cache_enabled or not redis.available():
        return outcome(load(), "BYPASS")
    if category == "search" and config.cache_search_repeats_only and not seen_recently(parameters):
        return outcome(load(), "BYPASS")
    revision = revisions.current()
    if revision is None:
        return outcome(load(), "BYPASS")
    cache_key = key(category, revision, parameters)
    entry = read(cache_key, schema)
    if entry is redis.UNAVAILABLE:
        return outcome(load(), "BYPASS")
    if entry is not None:
        return outcome(entry.model_dump(), "HIT")

    token = None
    lock_key = cache_key + ":lock"
    if lock and config.distributed_lock_enabled:
        token = locks.acquire(lock_key)
        if token is redis.UNAVAILABLE:
            return outcome(load(), "BYPASS")
        if token is None:
            # One delayed read limits REST commands on a hot miss. Reserve time for MongoDB.
            wait = min(
                config.distributed_lock_max_wait_ms / 1000,
                redis.request_deadline.get()
                - monotonic()
                - config.mongodb_operation_timeout_ms / 1000
                - config.redis_socket_timeout_seconds,
            )
            if wait > 0:
                sleep(wait)
                entry = read(cache_key, schema)
                if entry is not None and entry is not redis.UNAVAILABLE:
                    return outcome(entry.model_dump(), "HIT")
            return outcome(load(), "BYPASS")
    try:
        model = schema.model_validate(load())
        data = model.model_dump()
        payload = model.model_dump_json()
        if len(payload.encode()) > config.cache_max_value_bytes:
            return outcome(data, "BYPASS")
        seconds = ttl(data) if callable(ttl) else ttl
        jitter = int(seconds * config.cache_ttl_jitter_percent / 100)
        seconds = max(1, seconds - random.randint(0, jitter))
        # Always publish under the revision captured BEFORE loading from MongoDB.
        stored = redis.execute("SET", cache_key, payload, "EX", seconds)
        return outcome(data, "MISS" if stored is not redis.UNAVAILABLE else "BYPASS")
    finally:
        if token:
            locks.release(lock_key, token)


def cache_status():
    config = settings()
    return {
        "redis_enabled": config.redis_enabled,
        "cache_enabled": config.redis_enabled and config.cache_enabled,
        "provider": config.redis_provider,
        "connection": redis.connection_status(),
    }


def statistics():
    config = settings()
    data = cache_status()
    counts = redis.metrics()
    lookups = (counts["HIT"] + counts["MISS"]) if counts else 0
    names = ("search", "empty_search", "suggestion", "popular_search", "statistics")
    ttl = {name: getattr(config, f"cache_{name}_ttl_seconds") for name in names}
    ttl.update(
        visited_url=config.crawler_visited_url_ttl_seconds,
        rate_limit=config.rate_limit_window_seconds,
        lock=config.distributed_lock_ttl_seconds,
        analytics=config.popular_search_retention_seconds,
    )
    data.update(
        metrics_scope="process",
        hits=counts["HIT"] if counts is not None else None,
        misses=counts["MISS"] if counts is not None else None,
        bypasses=counts["BYPASS"] if counts is not None else None,
        operation_failures=counts["failures"] if counts is not None else None,
        hit_ratio=counts["HIT"] / lookups if lookups else None,
        ttl_seconds=ttl,
    )
    return data


def invalidate():
    revision = revisions.invalidate()
    log.info("cache_invalidated", extra={"outcome": "administrator"})
    return {"revision": revision}
