import json
import os
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, PositiveInt, SecretStr, model_validator
from pydantic_settings import SettingsConfigDict

from app.config.redis_configuration import RedisSettings

Weight = Annotated[float, Field(ge=0, le=1)]


class Settings(RedisSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_name: str = "SDSearch"
    app_version: str = "1.0.0"
    debug: bool = False
    api_prefix: str = "/api/v1"
    api_host: str = "0.0.0.0"
    api_port: PositiveInt = 8000
    api_timeout_seconds: PositiveInt = 15
    max_request_bytes: PositiveInt = 32768
    cors_allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "https://localhost"]
    )
    mongodb_uri: SecretStr | None = None
    mongodb_database: str = "sdsearch"
    mongodb_max_pool_size: PositiveInt = 10
    mongodb_min_pool_size: Annotated[int, Field(ge=0)] = 0
    mongodb_connect_timeout_ms: PositiveInt = 5000
    mongodb_server_selection_timeout_ms: PositiveInt = 5000
    mongodb_operation_timeout_ms: PositiveInt = 6000
    admin_api_key: SecretStr | None = None
    ssm_mongodb_uri_parameter: str = ""
    ssm_admin_api_key_parameter: str = ""
    aws_region: str = "ap-south-1"
    aws_ecr_repository: str = "sdsearch-backend"
    crawler_function_name: str = ""
    crawler_enabled: bool = True
    crawler_auto_schedule: bool = False
    crawler_user_agent: str = "SDSearchBot/1.0"
    crawler_contact_url: str = ""
    crawler_max_depth: Annotated[int, Field(ge=0, le=20)] = 3
    crawler_max_pages_per_run: Annotated[int, Field(ge=1, le=1000)] = 25
    crawler_max_pages_per_day: PositiveInt = 250
    crawler_concurrent_requests: Annotated[int, Field(ge=1, le=32)] = 4
    crawler_concurrent_requests_per_domain: PositiveInt = 1
    crawler_download_delay: Annotated[float, Field(ge=0)] = 2
    crawler_request_timeout: PositiveInt = 20
    crawler_max_retries: Annotated[int, Field(ge=0, le=10)] = 3
    crawler_lease_seconds: PositiveInt = 420
    crawler_run_seconds: Annotated[int, Field(ge=15, le=880)] = 270
    crawler_recrawl_interval_hours: PositiveInt = 168
    crawler_discover_external_domains: bool = False
    crawler_max_links_per_page: Annotated[int, Field(ge=1, le=1000)] = 100
    max_response_size_bytes: PositiveInt = 2097152
    max_indexed_content_length: Annotated[int, Field(ge=1, le=500000)] = 50000
    min_indexed_content_length: PositiveInt = 200
    max_indexed_pages: PositiveInt = 5000
    max_database_storage_mb: PositiveInt = 350
    search_default_limit: PositiveInt = 10
    search_max_limit: PositiveInt = 50
    search_max_query_length: PositiveInt = 256
    search_max_candidates: Annotated[int, Field(ge=1, le=5000)] = 500
    suggestion_max_limit: Annotated[int, Field(ge=1, le=100)] = 15
    ranking_text_weight: Weight = 0.45
    ranking_title_weight: Weight = 0.20
    ranking_quality_weight: Weight = 0.15
    ranking_authority_weight: Weight = 0.10
    ranking_freshness_weight: Weight = 0.10
    ranking_domain_diversity: Weight = 0
    enable_search_logging: bool = False
    search_log_retention_days: PositiveInt = 7
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @model_validator(mode="after")
    def check_limits(self):
        if not self.search_default_limit <= self.search_max_limit <= self.search_max_candidates:
            raise ValueError("Search limits must fit the candidate window")
        if self.min_indexed_content_length > self.max_indexed_content_length:
            raise ValueError("Minimum content length exceeds maximum")
        if self.mongodb_min_pool_size > self.mongodb_max_pool_size:
            raise ValueError("Minimum MongoDB pool size exceeds maximum")
        if self.crawler_lease_seconds < self.crawler_run_seconds + 10:
            raise ValueError("Queue leases must outlast the worker budget by ten seconds")
        if sum(self.ranking_weights) == 0:
            raise ValueError("At least one ranking weight must be positive")
        return self

    @property
    def ranking_weights(self):
        return (
            self.ranking_text_weight,
            self.ranking_title_weight,
            self.ranking_quality_weight,
            self.ranking_authority_weight,
            self.ranking_freshness_weight,
        )

    @property
    def user_agent(self):
        contact = self.crawler_contact_url
        return f"{self.crawler_user_agent} (+{contact})" if contact else self.crawler_user_agent


@lru_cache(maxsize=1)
def settings() -> Settings:
    options = json.loads(os.environ.get("RUNTIME_SETTINGS_JSON") or "{}")
    protected = {
        "app_env",
        "redis_enabled",
        "redis_provider",
        "redis_url",
        "upstash_redis_rest_url",
        "upstash_redis_rest_token",
        "rate_limit_hash_secret",
        "rate_limit_enabled",
        "ssm_upstash_url_parameter",
        "ssm_upstash_token_parameter",
        "ssm_rate_limit_hash_secret_parameter",
        "mongodb_uri",
        "admin_api_key",
        "ssm_mongodb_uri_parameter",
        "ssm_admin_api_key_parameter",
        "aws_region",
        "crawler_function_name",
        "crawler_auto_schedule",
    }
    if not isinstance(options, dict):
        raise TypeError("Runtime settings must be a JSON object")
    fields = {str(key).lower(): value for key, value in options.items()}
    if fields.keys() - Settings.model_fields.keys() or fields.keys() & protected:
        raise ValueError("Unknown or protected runtime setting")
    return Settings(**fields)
