from app.exceptions.application_exceptions import ApplicationError
from app.repositories import webpage_repository
from app.security.input_validation import object_id


def details(identifier):
    row = webpage_repository.get_visible(object_id(identifier))
    if row is None:
        raise ApplicationError(404, "PAGE_NOT_FOUND", "Webpage not found")
    limit = row.get("snippet_limit")
    return {**row, "id": str(row["_id"]), "description": row.get("description", "")[:limit]}


def remove(identifier):
    if not webpage_repository.remove(object_id(identifier)):
        raise ApplicationError(404, "PAGE_NOT_FOUND", "Webpage not found")
    return {"affected": 1}
