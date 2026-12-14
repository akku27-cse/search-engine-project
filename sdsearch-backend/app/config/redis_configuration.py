from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings

Seconds = Annotated[int, Field(ge=1, le=2592000)]
Namespace = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
Timeout = Annotated[float, Field(gt=0, le=5, allow_inf_nan=False)]
Limit = Annotated[int, Field(ge=1, le=1000000)]


def https_endpoint(value: str) -> str:
    parts = urlsplit(value)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.query
        or parts.fragment
        or parts.path not in ("", "/")
    ):
        raise ValueError("Upstash requires an HTTPS REST endpoint")
    return value.rstrip("/")


class RedisSettings(BaseSettings):
    app_env: Namespace = "development"
    redis_enabled: bool = False
    redis_provider: Literal["local", "upstash"] = "local"
    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")
    redis_key_prefix: Namespace = "sdsearch"
    redis_max_connections: Annotated[int, Field(ge=1, le=256)] = 10
    redis_connect_timeout_seconds: Timeout = 2
    redis_socket_timeout_seconds: Timeout = 2
    redis_max_retries: Annotated[int, Field(ge=0, le=2)] = 1
    redis_health_interval_seconds: Seconds = 30
    redis_circuit_breaker_enabled: bool = True
    redis_circuit_reset_seconds: Seconds = 15
    upstash_redis_rest_url: SecretStr | None = None
    upstash_redis_rest_token: SecretStr | None = None
    ssm_upstash_url_parameter: str = ""
    ssm_upstash_token_parameter: str = ""
    ssm_rate_limit_hash_secret_parameter: str = ""
    cache_enabled: bool = True
    cache_metrics_enabled: bool = True
    cache_search_repeats_only: bool = False
    cache_search_ttl_seconds: Seconds = 300
    cache_empty_search_ttl_seconds: Seconds = 30
    cache_suggestion_ttl_seconds: Seconds = 600
    cache_popular_search_ttl_seconds: Seconds = 900
    cache_statistics_ttl_seconds: Seconds = 60
    cache_max_value_bytes: Annotated[int, Field(ge=1, le=1048576)] = 131072
    cache_max_search_page: Annotated[int, Field(ge=1, le=100)] = 5
    cache_ttl_jitter_percent: Annotated[int, Field(ge=0, le=50)] = 10
    ranking_config_version: Namespace = "1"
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: Seconds = 60
    rate_limit_search_requests: Limit = 60
    rate_limit_suggestion_requests: Limit = 120
    rate_limit_statistics_requests: Limit = 30
    rate_limit_admin_requests: Limit = 10
    rate_limit_hash_secret: SecretStr | None = None
    distributed_lock_enabled: bool = True
    distributed_lock_ttl_seconds: Seconds = 10
    distributed_lock_max_wait_ms: Annotated[int, Field(ge=0, le=1000)] = 200
    crawler_redis_deduplication_enabled: bool = True
    crawler_visited_url_ttl_seconds: Seconds = 3600
    enable_popular_search_tracking: bool = False
    popular_search_retention_seconds: Seconds = 86400
    popular_search_max_terms: Annotated[int, Field(ge=1, le=10000)] = 1000

    @model_validator(mode="after")
    def validate_redis(self):
        if not self.redis_enabled:
            return self
        production = self.app_env.casefold() in {"prod", "production"}
        if self.redis_provider == "local":
            parts = urlsplit(self.redis_url.get_secret_value())
            if production or parts.scheme not in {"redis", "rediss"} or not parts.hostname:
                raise ValueError("Use a local Redis URI in development and Upstash in production")
        elif self.upstash_redis_rest_url:
            https_endpoint(self.upstash_redis_rest_url.get_secret_value())
        if production:
            if not (self.ssm_upstash_url_parameter or self.upstash_redis_rest_url):
                raise ValueError("An Upstash REST endpoint or SSM parameter is required")
            token = self.upstash_redis_rest_token
            if not (
                self.ssm_upstash_token_parameter or (token and token.get_secret_value().strip())
            ):
                raise ValueError("An Upstash REST token or SSM parameter is required")
            shared = self.rate_limit_hash_secret
            if (
                self.rate_limit_enabled
                and not self.ssm_rate_limit_hash_secret_parameter
                and (not shared or len(shared.get_secret_value().strip().encode()) < 32)
            ):
                raise ValueError("Production rate limiting requires a shared 32-byte secret")
        return self
