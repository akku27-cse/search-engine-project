import hashlib
import hmac
import logging
import math
import secrets
from threading import Lock
from time import monotonic

from botocore.exceptions import BotoCoreError, ClientError

from app.cache.cache_key_builder import key
from app.config.application_settings import settings
from app.config.database_configuration import secret
from app.database import redis_client as redis

log = logging.getLogger(__name__)
_development_secret = secrets.token_bytes(32)
_admin_lock = Lock()
_admin_until = 0
_admin_count = 0
WINDOW = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('PEXPIRE', KEYS[1], ARGV[1]) end
return {count, redis.call('PTTL', KEYS[1])}
"""


def local_admin_limit(limit, window):
    global _admin_count, _admin_until
    with _admin_lock:
        stamp = monotonic()
        if stamp >= _admin_until:
            _admin_count, _admin_until = 0, stamp + window
        _admin_count += 1
        return math.ceil(_admin_until - stamp) if _admin_count > limit else 0


def retry_after(category, identity):
    config = settings()
    limit = getattr(config, f"rate_limit_{category}_requests")
    if redis.available():
        try:
            shared = secret(
                config.ssm_rate_limit_hash_secret_parameter, config.rate_limit_hash_secret
            )
            if (
                config.app_env.casefold() in {"prod", "production"}
                and len(shared.strip().encode()) < 32
            ):
                raise ValueError("Missing shared rate-limit secret")
            digest = hmac.new(
                shared.encode() or _development_secret, identity.encode(), hashlib.sha256
            ).hexdigest()
            result = redis.execute(
                "EVAL",
                WINDOW,
                1,
                key("rate-" + category, digest),
                config.rate_limit_window_seconds * 1000,
            )
            if result is not redis.UNAVAILABLE:
                count, ttl_ms = result
                return max(1, math.ceil(ttl_ms / 1000)) if count > limit else 0
        except (BotoCoreError, ClientError, ValueError):
            log.debug("rate_limit_secret_unavailable")
    if category == "admin":
        return local_admin_limit(limit, config.rate_limit_window_seconds)
    return 0
