import asyncio
import re
from time import monotonic
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from app.config.application_settings import settings
from app.config.logging_configuration import request_id
from app.database.redis_client import request_deadline
from app.schemas.common_response_schema import error


class RequestContextMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        config = settings()
        headers = Headers(scope=scope)
        supplied = headers.get("x-request-id", "")
        identifier = supplied if re.fullmatch(r"[a-fA-F0-9-]{16,64}", supplied) else uuid4().hex
        token = request_id.set(identifier)
        remaining = config.api_timeout_seconds
        context = scope.get("aws.context")
        if context:
            remaining = min(remaining, max(0, context.get_remaining_time_in_millis() / 1000 - 0.2))
        deadline_token = request_deadline.set(monotonic() + remaining)
        started = False

        async def send_with_id(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                MutableHeaders(scope=message)["X-Request-ID"] = identifier
            await send(message)

        async def reject(status, code, message):
            await JSONResponse(error(code, message), status_code=status)(
                scope, receive, send_with_id
            )

        try:
            async with asyncio.timeout(remaining):
                length = headers.get("content-length", "0")
                if (
                    not length.isdigit()
                    or len(length) > 12
                    or int(length) > config.max_request_bytes
                ):
                    return await reject(413, "REQUEST_TOO_LARGE", "Request body exceeds the limit")
                body = bytearray()
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > config.max_request_bytes:
                        return await reject(
                            413, "REQUEST_TOO_LARGE", "Request body exceeds the limit"
                        )
                    body.extend(chunk)
                    if not message.get("more_body"):
                        break
                delivered = False

                async def replay():
                    nonlocal delivered
                    if delivered:
                        return await receive()
                    delivered = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}

                await self.app(scope, replay, send_with_id)
        except TimeoutError:
            if not started:
                await reject(504, "REQUEST_TIMEOUT", "Request deadline exceeded")
        finally:
            request_deadline.reset(deadline_token)
            request_id.reset(token)
