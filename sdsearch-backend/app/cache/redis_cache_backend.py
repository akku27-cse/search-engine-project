from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry


class RedisCacheBackend:
    def __init__(self, config):
        self.client = Redis.from_url(
            config.redis_url.get_secret_value(),
            max_connections=config.redis_max_connections,
            socket_connect_timeout=config.redis_connect_timeout_seconds,
            socket_timeout=config.redis_socket_timeout_seconds,
            health_check_interval=config.redis_health_interval_seconds,
            retry=Retry(NoBackoff(), 0),
            decode_responses=True,
            encoding_errors="replace",
        )

    def execute(self, command, *args):
        return self.client.execute_command(command, *args)
