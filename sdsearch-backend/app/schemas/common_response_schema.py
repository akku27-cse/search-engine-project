from typing import Generic, Literal, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ResponseEnvelope(BaseModel, Generic[T]):
    success: Literal[True] = True
    message: str
    data: T


class ErrorDetails(BaseModel):
    code: str
    details: str
    retry_after_seconds: int | None = None


class ErrorEnvelope(BaseModel):
    success: Literal[False] = False
    message: str
    error: ErrorDetails


def success(message, data):
    return {"success": True, "message": message, "data": data}


def error(code, message, details=None):
    return {
        "success": False,
        "message": message,
        "error": {"code": code, "details": details or message},
    }
