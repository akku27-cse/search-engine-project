import secrets
from typing import Annotated

from fastapi import Security
from fastapi.security import APIKeyHeader

from app.config.application_settings import settings
from app.config.database_configuration import secret
from app.exceptions.application_exceptions import ApplicationError

header = APIKeyHeader(name="X-Admin-Key", auto_error=False)


def require_admin(key: Annotated[str | None, Security(header)]):
    config = settings()
    expected = secret(config.ssm_admin_api_key_parameter, config.admin_api_key)
    if not expected:
        raise ApplicationError(503, "ADMIN_UNAVAILABLE", "Administration is unavailable")
    if not secrets.compare_digest(expected.encode(), (key or "").encode()):
        raise ApplicationError(401, "UNAUTHORIZED", "Valid administrator credentials required")
