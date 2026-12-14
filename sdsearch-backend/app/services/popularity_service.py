from time import time

from app.cache.cache_key_builder import key
from app.config.application_settings import settings
from app.database import redis_client as redis
from app.schemas.search_response_schema import Suggestions
from app.services.cache_service import cached

# Only exact public topics can become sorted-set members. Arbitrary user text,
# including names, contact details and multi-word personal queries, is discarded.
PUBLIC_TOPICS = frozenset(
    [
        "art",
        "astronomy",
        "biology",
        "books",
        "chemistry",
        "climate",
        "computing",
        "cooking",
        "culture",
        "design",
        "ecology",
        "education",
        "engineering",
        "environment",
        "geography",
        "geology",
        "history",
        "language",
        "literature",
        "mathematics",
        "music",
        "nature",
        "physics",
        "programming",
        "science",
        "space",
        "sports",
        "technology",
        "travel",
        "weather",
    ]
)
RECORD = """
if redis.call('ZSCORE', KEYS[1], ARGV[1]) or redis.call('ZCARD', KEYS[1]) < tonumber(ARGV[2]) then
    redis.call('ZINCRBY', KEYS[1], 1, ARGV[1])
    redis.call('EXPIRE', KEYS[1], ARGV[3])
end
return 1
"""


def window():
    seconds = settings().popular_search_retention_seconds
    timestamp = int(time())
    return key("topics", seconds, timestamp // seconds), seconds - timestamp % seconds


def record(query):
    config = settings()
    topic = query.casefold()
    if config.enable_popular_search_tracking and redis.available() and topic in PUBLIC_TOPICS:
        bucket, ttl = window()
        redis.execute("EVAL", RECORD, 1, bucket, topic, config.popular_search_max_terms, ttl)


class AnalyticsUnavailable(Exception):
    """The aggregation provider could not answer."""


def popular(limit):
    bucket, remaining = window()

    def load():
        terms = redis.execute("ZREVRANGEBYSCORE", bucket, "+inf", "3", "LIMIT", 0, limit)
        if terms is redis.UNAVAILABLE:
            raise AnalyticsUnavailable
        return {"suggestions": [term for term in terms if term in PUBLIC_TOPICS]}

    try:
        return cached(
            "popular",
            [bucket, limit],
            Suggestions,
            load,
            min(remaining, settings().cache_popular_search_ttl_seconds),
        )
    except AnalyticsUnavailable:
        return {"suggestions": []}, "BYPASS"
