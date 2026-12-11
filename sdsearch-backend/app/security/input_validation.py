from bson import ObjectId

from app.exceptions.application_exceptions import ApplicationError


def object_id(value):
    if not ObjectId.is_valid(value):
        raise ApplicationError(422, "INVALID_ID", "Invalid webpage identifier")
    return ObjectId(value)
