from app.schemas.common_response_schema import success
from app.services.statistics_service import readiness


def health():
    return success("Service ready", readiness())
