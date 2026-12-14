from app.config.application_settings import settings
from app.database.redis_client import connection_status
from app.schemas.common_response_schema import success
from app.services.statistics_service import readiness


def health():
    data = readiness()
    connection = connection_status()
    data["redis"] = connection
    data["cache"] = (
        "disabled"
        if not (settings().redis_enabled and settings().cache_enabled)
        else "ready"
        if connection == "connected"
        else "degraded"
    )
    return success("Service ready", data)
