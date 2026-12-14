import httpx
from upstash_redis import Redis

from app.config.database_configuration import secret
from app.config.redis_configuration import https_endpoint


class UpstashCacheBackend:
    def __init__(self, config):
        url = https_endpoint(
            secret(config.ssm_upstash_url_parameter, config.upstash_redis_rest_url)
        )
        token = secret(config.ssm_upstash_token_parameter, config.upstash_redis_rest_token)
        if not token.strip():
            raise ValueError("Missing Upstash token")
        self.client = Redis(url=url, token=token, rest_retries=0, allow_telemetry=False)
        # The pinned SDK creates an HTTPX client with timeout=None and exposes no
        # constructor option for timeouts. Configure its transport before first use.
        transport = self.client._http
        transport._client.close()
        transport._client = httpx.Client(
            verify=True,
            trust_env=False,
            timeout=httpx.Timeout(
                config.redis_socket_timeout_seconds, connect=config.redis_connect_timeout_seconds
            ),
            limits=httpx.Limits(
                max_connections=config.redis_max_connections,
                max_keepalive_connections=config.redis_max_connections,
            ),
        )

    def execute(self, command, *args):
        return self.client.execute([command, *args])
