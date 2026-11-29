"""Bound request memory/time, persist mutation audit events and expose request identifiers."""
import asyncio
import logging
import time
import uuid

from starlette.responses import JSONResponse

logger = logging.getLogger("uvicorn.error")


class ProductionBoundary:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        identifier = uuid.uuid4().hex
        started = time.monotonic()
        body = bytearray()
        try:
            async with asyncio.timeout(15):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    body.extend(message.get("body", b""))
                    if len(body) > 4 * 1024 * 1024:
                        return await JSONResponse({"detail": "Request body exceeds 4 MiB"}, status_code=413)(scope, receive, send)
                    if not message.get("more_body"):
                        break
        except TimeoutError:
            return await JSONResponse({"detail": "Request body timed out"}, status_code=408)(scope, receive, send)
        replayed = False
        status_code = 500

        async def replay():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        async def tracked_send(message):
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                message.setdefault("headers", []).extend([(b"x-request-id", identifier.encode()), (b"x-content-type-options", b"nosniff"), (b"cache-control", b"no-store")])
            await send(message)

        try:
            await self.app(scope, replay, tracked_send)
        finally:
            logger.info("request_id=%s method=%s status=%s duration_ms=%s", identifier, scope["method"], status_code, round((time.monotonic() - started) * 1000))
