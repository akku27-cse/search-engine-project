import logging
from uuid import uuid4

from app.config.application_settings import settings
from app.database import redis_client as redis

log = logging.getLogger(__name__)
RELEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""


def acquire(key):
    token = uuid4().hex
    result = redis.execute("SET", key, token, "NX", "EX", settings().distributed_lock_ttl_seconds)
    if result is redis.UNAVAILABLE:
        log.debug("distributed_lock_unavailable")
        return redis.UNAVAILABLE
    return token if result else None


def release(key, token):
    result = redis.execute("EVAL", RELEASE, 1, key, token)
    if result is redis.UNAVAILABLE or not result:
        log.debug("distributed_lock_expired_or_unavailable")
