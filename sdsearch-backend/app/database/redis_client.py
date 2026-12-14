import logging
from collections import Counter
from contextvars import ContextVar
from functools import lru_cache
from threading import Lock
from time import monotonic

from botocore.exceptions import BotoCoreError, ClientError
from httpx import HTTPError, TimeoutException, TransportError
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import RedisError, ResponseError
from redis.exceptions import TimeoutError as RedisTimeoutError
from upstash_redis.errors import UpstashError

from app.cache.cache_backend import CacheBackend
from app.config.application_settings import settings

log = logging.getLogger(__name__)
UNAVAILABLE = object()
INVALID_VALUE = object()
request_deadline = ContextVar("request_deadline", default=float("inf"))
_state_lock = Lock()
_init_lock = Lock()
_counts = Counter()
_last_success = _retry_after = _last_warning = float("-inf")


@lru_cache(maxsize=1)
def _backend() -> CacheBackend:
    config = settings()
    if config.redis_provider == "upstash":
        from app.cache.upstash_cache_backend import UpstashCacheBackend

        return UpstashCacheBackend(config)
    from app.cache.redis_cache_backend import RedisCacheBackend

    return RedisCacheBackend(config)


def available():
    return settings().redis_enabled and monotonic() >= _retry_after


def count(event):
    if settings().cache_metrics_enabled:
        with _state_lock:
            _counts[event] += 1


def metrics():
    with _state_lock:
        return _counts.copy() if settings().cache_metrics_enabled else None


def execute(command, *args):
    global _last_success, _retry_after, _last_warning
    config = settings()
    latest_start = request_deadline.get() - (
        config.redis_connect_timeout_seconds + config.redis_socket_timeout_seconds
    )
    if not available() or monotonic() >= latest_start:
        return UNAVAILABLE
    started = monotonic()
    # Never replay counters, analytics increments or lock acquisition after an ambiguous write.
    retries = config.redis_max_retries if command in {"GET", "MGET", "PING"} else 0
    for attempt in range(retries + 1):
        try:
            with _init_lock:
                if not available() or monotonic() >= latest_start:
                    return UNAVAILABLE
                backend = _backend()
            if monotonic() >= latest_start:
                return UNAVAILABLE
            result = backend.execute(command, *args)
        except (
            RedisError,
            UpstashError,
            HTTPError,
            BotoCoreError,
            ClientError,
            OSError,
            ValueError,
            KeyError,
            TypeError,
        ) as exc:
            if command == "GET" and (
                isinstance(exc, UnicodeDecodeError)
                or isinstance(exc, (ResponseError, UpstashError))
                and "WRONGTYPE" in str(exc)
            ):
                return INVALID_VALUE
            if (
                attempt < retries
                and isinstance(exc, (TransportError, RedisConnectionError, RedisTimeoutError))
                and monotonic() < latest_start
            ):
                continue
            count("failures")
            with _state_lock:
                stamp = monotonic()
                _last_success = float("-inf")
                if config.redis_circuit_breaker_enabled:
                    _retry_after = stamp + config.redis_circuit_reset_seconds
                if stamp - _last_warning >= config.redis_circuit_reset_seconds:
                    event = (
                        "redis_timeout_fallback"
                        if isinstance(exc, (TimeoutException, RedisTimeoutError))
                        else "redis_fallback"
                    )
                    log.warning(event, extra={"error_type": type(exc).__name__, "outcome": command})
                    _last_warning = stamp
            return UNAVAILABLE
        with _state_lock:
            _last_success = monotonic()
        log.debug(
            "redis_operation",
            extra={"outcome": command, "duration_ms": round((monotonic() - started) * 1000, 2)},
        )
        return result


def connection_status():
    if not settings().redis_enabled:
        return "disabled"
    if available() and monotonic() - _last_success < settings().redis_health_interval_seconds:
        return "connected"
    return "unavailable" if execute("PING") is UNAVAILABLE else "connected"
