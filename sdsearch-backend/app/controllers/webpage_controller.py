from app.schemas.common_response_schema import success
from app.services import webpage_service


def get_webpage(webpage_id: str):
    return success("Webpage retrieved", webpage_service.details(webpage_id))


def remove_webpage(webpage_id: str):
    return success("Webpage removed", webpage_service.remove(webpage_id))
