from functools import lru_cache
from time import monotonic

from pydantic import SecretStr

from app.config.application_settings import settings


@lru_cache(maxsize=12)
def read_parameter(name: str, cache_window: int) -> SecretStr:
    import boto3
    from botocore.config import Config

    client = boto3.client(
        "ssm",
        region_name=settings().aws_region,
        config=Config(connect_timeout=1, read_timeout=2, retries={"total_max_attempts": 1}),
    )
    value = client.get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]
    return SecretStr(value)


def secret(parameter: str, local: SecretStr | None) -> str:
    value = read_parameter(parameter, int(monotonic() // 300)) if parameter else local
    return value.get_secret_value() if value else ""
