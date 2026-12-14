from app.schemas.common_response_schema import success
from app.services import cache_service


def status():
    return success("Cache status retrieved", cache_service.cache_status())


def statistics():
    return success("Cache statistics retrieved", cache_service.statistics())


def invalidate():
    return success("Cache revision advanced", cache_service.invalidate())
