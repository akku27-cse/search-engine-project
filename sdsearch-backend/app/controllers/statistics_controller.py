from app.schemas.common_response_schema import success
from app.services.statistics_service import overview


def statistics():
    return success("Index statistics retrieved", overview())
