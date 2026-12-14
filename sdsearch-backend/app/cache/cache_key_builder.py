import hashlib
import json

from app.config.application_settings import settings


def key(category: str, *parameters) -> str:
    config = settings()
    payload = json.dumps(
        [config.mongodb_database, *parameters],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    digest = hashlib.sha256(payload.encode()).hexdigest()
    return f"{config.redis_key_prefix}:{config.app_env}:v1:{category}:{digest}"
