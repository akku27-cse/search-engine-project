from functools import lru_cache
from threading import Lock

from pymongo import MongoClient, ReadPreference
from pymongo.database import Database

from app.config.application_settings import settings
from app.config.database_configuration import secret
from app.exceptions.application_exceptions import ApplicationError

_client_lock = Lock()


@lru_cache(maxsize=1)
def _create_client() -> MongoClient:
    config = settings()
    uri = secret(config.ssm_mongodb_uri_parameter, config.mongodb_uri)
    if not uri:
        raise ApplicationError(503, "DATABASE_NOT_CONFIGURED", "Search database is unavailable")
    return MongoClient(
        uri,
        appname=config.app_name,
        tz_aware=True,
        connect=False,
        maxPoolSize=config.mongodb_max_pool_size,
        minPoolSize=config.mongodb_min_pool_size,
        serverSelectionTimeoutMS=config.mongodb_server_selection_timeout_ms,
        connectTimeoutMS=config.mongodb_connect_timeout_ms,
        timeoutMS=config.mongodb_operation_timeout_ms,
    )


def client() -> MongoClient:
    with _client_lock:
        return _create_client()


def database() -> Database:
    # Leases, visibility restrictions and cache generations require current primary reads.
    return client().get_database(
        settings().mongodb_database, read_preference=ReadPreference.PRIMARY
    )
